# Case Study 02 — Distributed Rate Limiter

**Why it's asked:** small scope, but it forces precise thinking about algorithms, distributed state, race conditions, and failure behavior. Extremely common as a warm-up or an embedded deep dive ("how would you rate limit this API?").

**Difficulty:** ★★☆ · **Level:** L4–L5 · **Time:** 30–45 min

**Patterns:** [contention](../06-patterns/03-contention.md) · [scaling reads](../06-patterns/04-scaling-reads.md)

**Animated walkthrough:**

![token-bucket animation](../diagrams/gifs/token-bucket.gif)

---

## 1. Requirements

**Functional**
- Limit requests per client (user ID / API key / IP) — e.g. 100 req/min.
- Multiple rules (per endpoint, per tier). Return `429` with `Retry-After` when exceeded.

**Non-functional**
- **Low latency**: adds < 1–2 ms per request.
- **Accurate-ish**: small over-admission is OK; must not block legitimate users unfairly.
- **Distributed**: many API servers, one logical limit per client.
- **Fault tolerant**: if the limiter breaks, decide: **fail open** (allow) or **fail closed** (deny). Usually fail open for user-facing APIs, fail closed for abuse-sensitive endpoints (login, OTP).

**Hard parts:** choosing the algorithm, sharing counters across servers without a hot bottleneck, and race conditions.

## 2. Where it lives

```mermaid
flowchart LR
    C[Client] --> GW[API gateway / middleware\nrate limiter]
    GW -->|allowed| API[API servers]
    GW -->|429 + Retry-After| C
    GW <-->|INCR / Lua script| R[(Redis cluster\ncounters per client)]
    Rules[(Rules config\ne.g. etcd)] -.-> GW
```

Put it in the gateway/middleware so every service gets it; counters in Redis so all gateway instances share state.

## 3. Algorithms

| Algorithm | How | Memory | Bursts | Accuracy | Use |
|---|---|---|---|---|---|
| **Fixed window** | counter per `(client, window)`; reset each window | tiny | ✗ 2× burst at window edges | low | simple quotas |
| **Sliding window log** | store timestamp of every request; count those in last N s | O(requests) | exact | high | low-rate, strict (e.g. 5 OTP/hour) |
| **Sliding window counter** | weighted blend of previous and current fixed windows | tiny | smooths edge burst | good (approx) | **default for APIs** |
| **Token bucket** | bucket fills at r tokens/s up to capacity b; request takes 1 token | 2 numbers | ✓ allows bursts up to b | good | **default when bursts are OK** (AWS, Stripe) |
| **Leaky bucket** | queue drains at fixed rate | queue | smooths output | good | traffic shaping, not API limits |

### Token bucket

```mermaid
flowchart LR
    R[Refill: r tokens/sec\nup to capacity b] --> B[(Bucket\ntokens ≤ b)]
    Req[Request] --> Q{tokens ≥ 1?}
    B --> Q
    Q -->|yes: take 1| OK[Allow]
    Q -->|no| Deny[429\nRetry-After = 1/r]
```
State per client: `{tokens, last_refill_ts}`. On each request: `tokens = min(b, tokens + (now - last) × r)`; if ≥ 1, decrement and allow. Lazy refill → no background timers.

### Sliding window counter
`count = prev_window_count × (overlap fraction) + current_window_count`. e.g. limit 100/min, now is 15 s into the current minute: `count = prev × 0.75 + curr`. Two counters per client; approximates a true sliding window well (Cloudflare reported ~0.003% error).

## 4. Making it distributed & atomic

**Race:** two gateways read `count=99`, both increment, both allow → 101. Fix: make check-and-increment **atomic in Redis**:
- `INCR` + `EXPIRE` for fixed/sliding counters (INCR is atomic), or
- a **Lua script** (`EVAL`) that reads, refills, decides, and writes token-bucket state in one atomic step, or
- Redis `MULTI/EXEC`.

**Sharding:** key by client ID → Redis Cluster hashes to a slot. Hot client? A single key still handles ~100k ops/s; beyond that, split into N sub-buckets and sum (approximate).

**Latency:** one Redis round trip (~0.5 ms) per request. To cut it: **local token buckets per gateway** synced to Redis periodically (approximate but fast), or batch: each gateway grabs 10 tokens at a time from Redis and serves locally.

**Multi-region:** per-region limiters (each region gets a share of the quota) — exact global limits across regions aren't worth the latency.

## 5. Rules & responses

- Rules in a config store (etcd/Consul) hot-reloaded: `{scope: user|ip|key, endpoint, limit, window, algorithm}`.
- Response: `429`, headers `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`, `Retry-After`.
- Tiered limits (free vs paid), and a separate **global** limit to protect the backend regardless of client.

## 6. Failure modes

- Redis unreachable → **fail open** with a local in-memory fallback limiter (per-gateway, coarse) and alert loudly. For login/OTP endpoints, fail closed.
- Redis slow → timeout at 5 ms, then fail open.
- Clock skew between gateways → use Redis `TIME` inside the Lua script, not local clocks.
- Memory: keys expire (`EXPIRE` = window) so idle clients cost nothing.

## 7. Wrap-up

- Metrics: 429 rate per endpoint, limiter latency p99, Redis errors, hot keys.
- Mention: rate limiting is also a load-shedding tool (global limit) and an abuse tool (per-IP on auth endpoints).

## Deep-dive ladders (Bad → Good → Great)

**Atomic check-and-increment across many gateways**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Read counter → compare → write, in app code | two gateways race → over-admission; wrong under exactly the load you built it for |
| 🟨 Good | Redis `INCR` + `EXPIRE` (fixed/sliding counter) — atomic | correct and one round trip; fixed window has the edge-burst flaw, sliding counter fixes it |
| 🟩 Great | Lua script implementing token bucket (refill + take) atomically, using Redis `TIME`; local pre-buckets for latency | burst-friendly, clock-skew-proof, sub-ms; batches tokens per gateway when latency matters |

**Failure behavior**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Redis down → 500s for every request | the limiter became the outage |
| 🟨 Good | Timeout 5 ms then fail open; alert | protects availability for user-facing APIs |
| 🟩 Great | Fail open for normal endpoints, fail closed (local fallback limiter) for auth/OTP; per-region quotas; global limit as load shedding | different endpoints have different risk; limiter doubles as overload protection |

## Common follow-ups

- *Client-side vs server-side?* Both: client-side backoff is polite; server-side is the enforcement.
- *Rate limit by what for anonymous traffic?* IP (with care for NAT/corporate IPs), device fingerprint, or require auth.
- *Burst of 1000 at t=0 with 100/min limit?* Token bucket with b=100 allows 100 then 429s; sliding window same; fixed window could allow 200 across a boundary — that's the edge-burst flaw.
- *How does Stripe/AWS do it?* Token buckets; AWS API Gateway uses token bucket with burst + steady rate.

## Level expectations

| Mid-level (L4) | Senior (L5) | Staff (L6) |
|---|---|---|
| Knows token bucket vs sliding window; Redis counter; 429 + headers | Atomicity via Lua/INCR; chooses algorithm per requirement with the burst tradeoff; fail-open/closed by endpoint; rules config; hot client handling | Multi-region quota splitting, local-bucket batching to cut latency, limiter as admission control integrated with SLOs, cost of exactness |
