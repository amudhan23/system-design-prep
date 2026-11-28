# Case Study 01 — URL Shortener (bit.ly / TinyURL)

**Why it's asked:** a warm-up that tests whether you can do the full framework cleanly: estimates, a simple API, key generation, caching, and a couple of honest tradeoffs. Nail the *shape* here; the harder problems reuse it.

**Difficulty:** ★☆☆ · **Typical level:** L4–L5 · **Time:** 35–45 min

**Patterns:** [scaling reads](../06-patterns/04-scaling-reads.md)

---

## 1. Requirements (3 min)

**Functional**
- Given a long URL, return a short URL (`https://sho.rt/Ab3xY9z`).
- Visiting the short URL redirects to the long URL.
- Optional: custom alias, expiry, basic click analytics.

**Non-functional**
- **Highly available** — a down redirect service breaks links all over the internet.
- **Low-latency redirects** (< 50 ms server-side).
- **Read-heavy**: ~100:1 read:write.
- Short URLs should not be guessable/enumerable (security), and must be unique.
- Durable: links live for years.

**The hard part:** it's *not* scale. It's (a) unique, non-guessable key generation without a single bottleneck, and (b) making redirects fast and available. Say this.

## 2. Estimates (2 min)

- 100M new URLs/month → **~40 writes/s**.
- 100:1 → **~4k reads/s avg, ~12k peak**.
- 5 years × 100M × 12 = **6B rows**. ~500 B/row → **~3 TB**. Fits one big DB; sharding is optional.
- Key length: base62 (`a-zA-Z0-9`). 62^6 = 57B, 62^7 = 3.5T. **7 chars** gives plenty of headroom.
- Cache hot 20%: 6B × 0.2 × 500 B ≈ way more than needed — but *daily-hot* is far smaller; say ~50 GB Redis for the hot set.

*Decision:* single Postgres (or a KV store) + Redis cache + stateless API tier. The design is simple; the discussion is about correctness and edge cases.

## 3. API

```
POST /v1/urls           {long_url, custom_alias?, expires_at?}   → 201 {short_url}
GET  /{short_code}      → 302 Location: <long_url>   (301 if you want browser caching, but then you lose analytics)
GET  /v1/urls/{code}/stats  → {clicks, ...}   (if analytics in scope)
```
- Auth via API key / bearer token for creation; redirects are public.
- **301 vs 302**: 301 is cached by browsers → fewer hits, no analytics, can't change the target. 302 → every click hits you, gives analytics, allows updates. Pick 302 if analytics matter, 301 otherwise. Interviewers like hearing this.

## 4. Data model

```
urls(short_code PK, long_url, user_id, created_at, expires_at)
clicks(short_code, ts, referrer, ua, country)   -- append-only, separate store if analytics in scope
```
Index: PK on `short_code` (that's the only hot query). Optional unique index on `long_url` if you want to dedupe.

## 5. High-level design

```mermaid
flowchart LR
    U[Browser] -->|GET /Ab3xY9z| LB[Load balancer]
    LB --> API[Stateless API servers]
    API -->|1. lookup| C[(Redis cache\nshort_code → long_url)]
    C -.->|miss| DB[(Primary DB\nurls table)]
    DB --> R1[(read replica)]
    API -->|302 redirect| U
    W[Client creating link] -->|POST /urls| LB
    API -->|allocate code| KGS[Key generation\nservice]
    API -->|insert| DB
    API -.->|click event| K[[Kafka]] --> AN[(Analytics store)]
```

**Redirect path:** LB → API → Redis GET → (miss) DB → set cache → 302. Fire-and-forget a click event to Kafka.

**Create path:** validate URL → get a unique code → insert → return.

## 6. Deep dive A — key generation (the main one)

| Option | How | Pros | Cons |
|---|---|---|---|
| **Hash the long URL** (MD5/SHA → base62 → take 7 chars) | deterministic | same URL → same code (dedupe for free) | collisions after truncation → must check DB and retry; predictable from URL |
| **Auto-increment ID → base62** | DB sequence, encode | simple, no collisions | **guessable/enumerable** (competitors scrape your links); single sequence = write bottleneck in a sharded DB |
| **Random 7-char string** | generate, check uniqueness | unguessable | collision check each time (cheap with a unique index; retry on conflict) |
| **Pre-generated keys (KGS)** | a service pre-generates millions of random unique keys into a `unused_keys` table; API servers grab batches | no collision check on the hot path; unguessable; fast | KGS is another component; must handle concurrent grabs (each server takes a batch of 1000 and holds them in memory; lost batch on crash is fine — 1000 keys out of 3.5T) |
| **Snowflake-style ID → base62** | time + machine + sequence | distributed, no coordination | ~11 chars; time-sortable (slightly guessable) |

**Pick:** random codes with a unique-index insert and retry-on-conflict (simplest correct thing), *or* a KGS if you want zero hot-path checks. Mention you'd add a check-digit or just enumerate-protect via rate limiting.

**Custom aliases:** same table, `INSERT ... ON CONFLICT DO NOTHING`; 409 if taken. Reserve a blocklist (`admin`, `login`, profanity).

## 7. Deep dive B — making redirects fast & available

- **Cache**: cache-aside in Redis, TTL ~24 h, LFU eviction (very long-tail distribution). Expected hit rate > 90% because click traffic is heavily skewed to recent/popular links.
- **Negative caching**: cache "not found" for a minute so bots scanning random codes don't hammer the DB. Or a Bloom filter of all codes (6B codes × 10 bits ≈ 7.5 GB — feasible in memory, rebuilt periodically).
- **Availability**: multi-AZ API + Redis cluster + DB with a hot standby. Redirect reads can come from replicas (eventual consistency is fine: a link created 100 ms ago can tolerate a miss-then-retry).
- **Geo**: put API + cache in multiple regions; DB replicated cross-region (async); writes go to the home region. A new link may take a second to appear globally — acceptable.
- **CDN?** Could cache 301 responses at the edge keyed by path; only if you chose 301 and don't need analytics.

## 8. Deep dive C — analytics without slowing redirects

- Never write to the DB synchronously on a click. Emit `{code, ts, country, referrer}` to Kafka (fire-and-forget, sampled if needed).
- A stream job aggregates into per-code counters (Redis `INCR` for real-time, hourly rollups into a columnar store like ClickHouse for dashboards).
- Exact counts aren't required → at-least-once + approximate is fine; say so.

## 9. Scaling further (if asked)

- DB sharding by `hash(short_code)` when > ~10k writes/s or rows exceed one box. The lookup is by code, so every query hits one shard — ideal.
- Expiry: lazy delete on read + a nightly job. In Cassandra/Dynamo, use a TTL column.

## 10. Wrap-up: failure modes & ops

- Redis down → DB takes 12k QPS; fine for an indexed PK lookup on Postgres with replicas; still add load shedding.
- KGS down → API servers have in-memory batches; fall back to random+retry.
- Monitor: redirect p99, cache hit rate, 404 rate (scanning), DB replication lag, Kafka lag.
- Abuse: rate-limit creation per API key/IP; scan URLs against a malware list (async; flag and disable).

## Deep-dive ladders (Bad → Good → Great)

**Key generation**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | MD5 the URL, take 7 chars | collisions need a DB check + retry; predictable; no custom aliases without special-casing |
| 🟨 Good | Random base62 + unique index, retry on conflict | unguessable, simple, correct; retry probability negligible at 6B/3.5T |
| 🟩 Great | Pre-generated key service handing out batches + unique index as the safety net | zero hot-path collision checks, survives KGS outage via fallback to random; discusses enumeration defense and rate limits |

**Redirect latency & availability**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Every redirect hits Postgres | 12k QPS on an indexed PK is survivable but fragile; one DB outage = every link on the internet dead |
| 🟨 Good | Redis cache-aside, TTL, multi-AZ API + replicas | > 90% hit rate on a long-tail skewed workload; DB failure tolerated by replicas |
| 🟩 Great | + negative caching / Bloom filter for scans, regional caches, 301 vs 302 decided by analytics needs, click events async | handles bots, cross-region latency, and keeps analytics off the hot path |

## Common follow-ups

- *Why not a 301?* → analytics + mutability; 302 costs more traffic.
- *How do you prevent enumeration?* → random codes + rate limiting + no sequential IDs.
- *Same long URL twice?* → either dedupe (unique index on long_url, return existing) or not (per-user links with separate analytics). Ask the interviewer.
- *What if two servers pick the same random code?* → unique index; the loser retries. Probability at 6B used / 3.5T space ≈ 0.2% per attempt.

## Level expectations

| Mid-level (L4) | Senior (L5) | Staff (L6) |
|---|---|---|
| Working create/redirect, base62, one DB, maybe a cache | Numbers that justify 'small system'; key-generation tradeoffs with a decision; 301/302 reasoning; cache + negative cache; analytics via events; abuse controls | Discusses KGS failure modes, enumeration/abuse economics, multi-region write routing, cost of analytics retention, and what they'd *not* build |
