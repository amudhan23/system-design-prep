# Case Study 08 — Ticket Booking (Ticketmaster / flash sale / hotel reservation)

**Why it's asked:** the **consistency** problem. Thousands of people want the same seat at the same second; exactly one may get it; the system must not fall over when 1M people hit "buy" at 10:00:00. Variants: hotel booking (Alex Xu Vol 2), flash sale, Amazon Lightning Deal, movie seats.

**Difficulty:** ★★★ · **Level:** L5–L6 · **Time:** 45 min

**Patterns:** [contention](../06-patterns/03-contention.md) · [multi-step](../06-patterns/07-multi-step-processes.md) · [scaling reads](../06-patterns/04-scaling-reads.md)

**Animated walkthrough:**

![seat-booking animation](../diagrams/gifs/seat-booking.gif)

---

## 1. Requirements

**Functional**
- Browse events, view seat map with availability.
- Reserve seats (held for ~10 min while paying), then confirm purchase.
- Search events (defer).

**Non-functional**
- **No double booking** — strong consistency on seat state.
- Handle extreme spikes: popular on-sale = 100k–1M users in the first minute for ~50k seats.
- Availability for browsing; booking path may queue but must not corrupt.
- Low latency for seat map (< 500 ms), tolerable latency for reservation (seconds).

**Hard parts:** atomic seat reservation under contention; surviving the thundering herd; keeping the seat map fresh without hammering the DB.

## 2. Estimates

- Normal day: tiny. The design is for the **spike**: 1M users × a few requests = ~ millions of requests over 1–2 min → ~50k QPS on seat-map reads, ~10k/s reservation attempts for seats that are mostly already gone.
- Data: events × seats is small (50k seats × 10k events = 500M rows over time) → relational DB easily.

## 3. API

```
GET  /v1/events/{id}                         → {event, venue, sections}
GET  /v1/events/{id}/seats?section=          → [{seat_id, status}]        (cached, slightly stale OK)
POST /v1/reservations     {event_id, seat_ids[]}  Idempotency-Key  → {reservation_id, expires_at} | 409
POST /v1/reservations/{id}/confirm  {payment_token}  → {order_id} | 410 expired
DELETE /v1/reservations/{id}
```

## 4. Data model

```
events(id, name, venue_id, starts_at, on_sale_at)
seats(id, event_id, section, row, number, price_tier)
seat_status(seat_id PK, event_id, status[AVAILABLE|HELD|BOOKED], hold_id, hold_expires_at, version)
reservations(id, user_id, event_id, seat_ids[], status[HELD|CONFIRMED|EXPIRED|CANCELLED], expires_at)
orders(id, reservation_id, user_id, amount, payment_ref)
```
Postgres; **shard by `event_id`** so one event's seats are on one shard → single-shard transactions for a reservation.

## 5. High-level design

```mermaid
flowchart LR
    U[Users] --> CDN[CDN / static seat map] 
    U --> LB[LB] --> WR[Virtual waiting room\nqueue + token] 
    WR --> API[Booking API]
    API -->|seat availability| C[(Redis cache\nevent → seat bitmap)]
    API -->|reserve, txn| DB[(Postgres\nsharded by event)]
    API --> PAY[Payment service]
    DB -->|CDC| K[[Kafka]] --> C
    EXP[Hold expiry worker] --> DB
    API --> ES[(Search index)]
```

## 6. Deep dive A — atomic reservation (no double booking)

**Option 1 — DB transaction with row locks:**
```sql
BEGIN;
SELECT * FROM seat_status WHERE seat_id IN (...) AND event_id = ? FOR UPDATE;   -- lock
-- check all AVAILABLE (or HELD by me / expired hold)
UPDATE seat_status SET status='HELD', hold_id=?, hold_expires_at=now()+'10 min' WHERE seat_id IN (...);
INSERT INTO reservations ...;
COMMIT;
```
Correct, simple, single shard. Under contention, lock waits pile up — mitigate by ordering seat IDs (avoid deadlocks) and keeping transactions tiny.

**Option 2 — optimistic / conditional update (no explicit locks):**
```sql
UPDATE seat_status SET status='HELD', hold_id=?, hold_expires_at=...
WHERE seat_id = ? AND (status='AVAILABLE' OR (status='HELD' AND hold_expires_at < now()));
-- affected rows = 1 → got it; 0 → someone else did
```
For multi-seat: do all in one transaction and roll back if any affected count is 0. Great for flash sales (one SKU → `UPDATE stock SET qty = qty-1 WHERE id=? AND qty > 0`).

**Option 3 — Redis lock/lease as a pre-filter:** `SET seat:{id} user NX PX 600000` is fast and cheap but Redis is not the source of truth; still confirm in the DB. Use it to shed the 99% of losing requests before they touch Postgres.

**Pick:** Option 2 (conditional update) in Postgres as the source of truth, with Option 3 in front during spikes. Say *why* the DB wins: durable, transactional, auditable.

**Hold expiry:** `hold_expires_at` makes expiry *lazy* (an expired hold is treated as available by the conditional update) plus a background sweeper that flips them back and publishes updates — no reliance on a timer firing exactly.

**Confirm:** `UPDATE ... SET status='BOOKED' WHERE hold_id=? AND status='HELD' AND hold_expires_at > now()` inside a transaction with the order insert; payment via idempotency key; if payment succeeds but confirm fails → reconcile job (payment ref stored first, outbox pattern).

## 7. Deep dive B — surviving the on-sale spike

```mermaid
flowchart LR
    M[1M users at 10:00] --> WR[Waiting room\nassign queue position, token]
    WR -->|admit N per second| B[Booking API\nrate ~ what DB handles]
    WR -. position updates via SSE .-> M
    B --> DB[(DB)]
```

- **Virtual waiting room**: before on-sale, users land on a queue page; a token service admits users at a controlled rate (e.g. 500/s) with a signed, short-lived token the API requires. Everyone else sees "you're #43,210, ~4 min" via SSE. This turns a 1M spike into a flat, DB-sized flow. (This is what Ticketmaster, Queue-it, Shopify do.)
- **Seat map reads**: serve from Redis (a bitmap/hash per event section), updated via CDC from the DB in ~100 ms; clients poll every few seconds or get SSE pushes per section. Stale by a second is fine — the reservation is the truth. Never let 1M users `SELECT` the DB.
- **Randomization / fairness**: random admit order within a time window rather than strict FIFO (bots click first); bot protection (captcha, device attestation, per-account limits).
- **Hot shard**: one event = one shard; scale that shard up (it's one event) and keep transactions tiny; pre-warm caches.
- **Rate limit** per user: N reservation attempts/min.

## 8. Deep dive C — payments & the saga

reservation HELD → payment authorized (idempotent via provider) → confirm (BOOKED) → capture. Failures: payment declined → release hold; confirm fails after payment auth → compensating void/refund via a reconciliation job driven by an outbox/event log. See [distributed transactions](../01-fundamentals/15-distributed-transactions.md).

## 9. Wrap-up

- Metrics: reservation success rate, DB lock wait time, 409 rate, hold → confirm conversion, waiting-room admit rate vs DB p99, double-booking count (must be 0 — add an invariant check job).
- Degradation: payment slow → extend holds slightly; cache down → serve seat map from DB *with* admission control; search down → browsing by URL still works.
- Admission control is the lever: turn the admit rate down when DB p99 rises.

## Deep-dive ladders (Bad → Good → Great)

**Reserving a seat**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Read seat status, if AVAILABLE then write HELD | two readers both see AVAILABLE → double booking |
| 🟨 Good | Conditional `UPDATE … WHERE status='AVAILABLE'` (or `SELECT FOR UPDATE` in a txn); affected rows decide | exactly one winner; single-shard since sharded by event |
| 🟩 Great | + Redis lease pre-filter during spikes, lazy hold expiry, idempotent confirm with payment saga and reconciliation | survives 1M attempts for 50k seats without corrupting state |

**Surviving the on-sale spike**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Let everyone hit the booking API | DB melts; everyone fails |
| 🟨 Good | Cache the seat map (CDC-fed), rate-limit per user, autoscale API | reads offloaded; writes still bursty |
| 🟩 Great | Virtual waiting room with signed admit tokens at a controlled rate, randomized admission, bot defense, admit rate tied to DB p99 | turns a spike into a flat flow; fairness; operational lever |

## Common follow-ups

- *General admission (no seats, just a count)?* Single row counter → `UPDATE ... WHERE remaining > 0`, or Redis `DECR` with DB reconciliation; shard the counter into buckets if it's a hot row.
- *Hotel rooms (Alex Xu)?* Inventory per (hotel, room_type, date) — reserve = conditional decrement across a date range in one transaction; same pattern.
- *Why not just a queue of purchase requests processed serially?* It works (Kafka partition per event → single consumer = total order) and some do it; downside: user waits for async result; the conditional update gives immediate feedback and the same correctness.
- *Multi-region?* Booking for an event is pinned to one region (its shard's leader); browsing is global.

## Level expectations

| Mid-level (L4) | Senior (L5) | Staff (L6) |
|---|---|---|
| Seats table + transaction; payment; basic caching | Conditional update vs lock reasoning; hold expiry; waiting room; seat-map cache via CDC; saga for payment; hot-shard note | Queue-serialized alternative tradeoffs, fairness/bot economics, GA counters with sharding, multi-event isolation, Shopify/Ticketmaster references |
