# API Design & Idempotency

**One line:** interviewers check whether your API is realistic (auth, pagination, errors, versioning) and whether retries are safe (idempotency). Five minutes on this buys a lot of credibility.

## REST vs gRPC vs GraphQL (one line each)

| Style | Use when |
|---|---|
| **REST / JSON over HTTP** | Public/external APIs, browser clients, simple CRUD. Default in interviews |
| **gRPC** (protobuf, HTTP/2) | Internal service-to-service: typed, fast, streaming, codegen |
| **GraphQL** | Many client types needing different shapes of the same graph (mobile vs web); risk of expensive queries |

## A good REST surface

```
POST   /v1/posts                      create         → 201 {post}
GET    /v1/posts/{id}                 read           → 200 {post}
PATCH  /v1/posts/{id}                 partial update → 200
DELETE /v1/posts/{id}                 → 204
GET    /v1/users/{id}/posts?cursor=&limit=20   list → 200 {items, next_cursor}
```

Rules:
- **Auth** in `Authorization: Bearer <token>`; the **caller's identity comes from the token, never from the body**. (`POST /feed {user_id}` is a classic red flag — anyone can read anyone's feed.)
- **Pagination by cursor** (opaque, encodes `(created_at, id)`), not `offset` (slow at depth, duplicates when data changes).
- **Versioning** in the path (`/v1`) or header; never break old clients.
- **Errors**: proper status codes (400 validation, 401/403 auth, 404, 409 conflict, 429 rate limit, 5xx) + a machine-readable error body `{code, message, retry_after}`.
- **Rate limiting** headers (`X-RateLimit-Remaining`, `Retry-After`).
- **Filtering/sorting** as query params; **field selection** (`?fields=`) if payloads are large.
- Long-running operations → `202 Accepted` + a job resource to poll (`GET /jobs/{id}`), or a webhook/SSE.

## Idempotency — the thing that actually gets deep-dived

Networks fail *after* the server processed the request but *before* the client got the response. The client retries. Without idempotency: double charge, duplicate post, double booking.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    participant K as Idempotency store (Redis/DB)
    participant D as DB
    C->>S: POST /payments  Idempotency-Key: 7f3a…
    S->>K: SETNX 7f3a… = IN_PROGRESS (TTL 24h)
    K-->>S: OK (new)
    S->>D: charge, insert payment
    S->>K: SET 7f3a… = {status:201, body}
    S--xC: response lost!
    C->>S: POST /payments  Idempotency-Key: 7f3a…  (retry)
    S->>K: GET 7f3a…
    K-->>S: {status:201, body}
    S-->>C: 201 (same body, no second charge)
```

Implementation notes:
- Client generates the key (UUID) per *logical* operation; server stores key → result for ~24 h.
- Scope the key by user/tenant so one client can't collide with another.
- If the key is `IN_PROGRESS` → return 409 / wait, don't process twice.
- Same key + **different payload** → 422 (misuse).
- Inherent idempotency: `PUT` (set to this value), `DELETE`, "set status = X" are naturally safe; "increment", "append", "charge" are not → need the key.
- Downstream: pass the key through so the payment provider dedupes too (Stripe does exactly this).

## Retries done right

- Retry only **idempotent** calls or calls with an idempotency key.
- **Exponential backoff + jitter** (`base × 2^n ± random`) — plain backoff causes synchronized retry storms.
- Cap retries; honor `Retry-After`; use a **circuit breaker** to stop hammering a dead dependency.
- Timeouts everywhere (connect + read), and budgets across hops so a 1 s SLA isn't blown by three 500 ms retries.

## In the interview, say

- "Writes accept an `Idempotency-Key`; I store key → response in Redis for 24 h so client retries are safe."
- "Cursor pagination — the cursor encodes `(created_at, id)`."
- "The user ID comes from the JWT, not the request body."
- "Internal services talk gRPC; the public edge is REST/JSON."
- "Long operations return 202 with a job ID; the client polls or gets a webhook."
