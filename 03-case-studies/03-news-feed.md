# Case Study 03 — News Feed (Twitter / Instagram / Facebook)

**Why it's asked:** the canonical "read-heavy with a fan-out problem". Meta asks it (or a variant: Stories, Reels, comments) constantly. The deep dive everyone expects is **fan-out on write vs read and the celebrity problem**.

**Difficulty:** ★★☆ · **Level:** L5 · **Time:** 45 min

**Patterns:** [scaling reads](../06-patterns/04-scaling-reads.md) · [real-time updates](../06-patterns/01-realtime-updates.md) (optional)

**Animated walkthrough:**

![fanout animation](../diagrams/gifs/fanout.gif)

---

## 1. Requirements

**Functional**
- Users follow others. Users post (text + media). Users see a feed of posts from people they follow, newest-first (ranking is a follow-up).
- Defer: comments, likes counts, DMs, search, ads.

**Non-functional**
- **Read-heavy**: feed loads ≫ posts.
- **Feed latency** < 200 ms p99. Posting can take ~1–2 s to appear in followers' feeds (eventual consistency OK — say it).
- Highly available; losing a post is not OK (durable), a slightly stale feed is OK.
- Scale: 300M DAU.

**Hard part:** fan-out for users with millions of followers; keeping feeds fresh for 300M people cheaply.

## 2. Estimates

- Feed reads: 300M × 10/day = 3B/day → **35k QPS avg, ~100k peak**.
- Posts: 300M × 0.5/day → **~1.7k/s avg, 5k peak**.
- Avg followers 200 → fan-out writes = 5k × 200 = **1M feed-cache writes/s at peak**. Feasible for Redis cluster… but a 50M-follower celebrity post = 50M writes. **That's the problem.**
- Feed cache: 300M users × 500 post IDs × 8 B ≈ **1.2 TB** → Redis cluster, ~40 nodes.
- Media: 15M images/day × 300 KB ≈ 4.5 TB/day → blob + CDN.

## 3. API

```
POST /v1/posts              {text, media_ids[]}            → {post_id}
GET  /v1/feed?cursor=&limit=20                             → {posts[], next_cursor}
POST /v1/users/{id}/follow  / DELETE
```
User identity from the auth token. Cursor = `(score, post_id)`.

## 4. Data model

```
users(id, name, ...)
follows(follower_id, followee_id, created_at)   PK (follower_id, followee_id); index (followee_id)  -- "who follows X" for fan-out
posts(id, author_id, text, media_urls, created_at)  -- id = Snowflake (time-sortable)
feed cache: Redis LIST or ZSET per user: feed:{user_id} → [post_id...] capped at ~500
post cache: Redis HASH post:{id} → {author, text, media, ts}
```
Posts table: shard by `author_id` (or post id). Follows: shard by `follower_id` for "who do I follow", and keep a **reverse index** sharded by `followee_id` for "who follows me" (two tables / a GSI).

## 5. High-level design

```mermaid
flowchart LR
    C[Client] --> LB[LB] --> API[API / Feed service]
    API -->|write post| PDB[(Posts DB\nsharded)]
    API -->|publish| K[[Kafka: post_created]]
    K --> FO[Fan-out workers]
    FO -->|get followers| FDB[(Follow graph\n+ cache)]
    FO -->|"LPUSH feed:follower_id"| FC[(Feed cache\nRedis cluster)]
    API -->|read feed| FC
    API -->|hydrate post ids| PC[(Post cache)]
    PC -.-> PDB
    API --> Blob[(Blob + CDN)]
```

**Post path:** API → insert post → outbox/Kafka event → fan-out workers fetch follower list → push `post_id` onto each follower's feed list (trim to 500).

**Read path:** API → `LRANGE feed:{me} 0 19` → hydrate post IDs from post cache (MGET) → fill user info → return. Two cache round trips, ~5 ms.

## 6. Deep dive A — fan-out on write vs read vs hybrid

```mermaid
flowchart TB
    subgraph W [Fan-out on write - push]
        w1[Post] --> w2[Write post_id into\nevery follower's feed cache]
        w2 --> w3[Read = one list fetch\nfast]
    end
    subgraph R [Fan-out on read - pull]
        r1[Read feed] --> r2[Fetch my followees\nfetch each one's recent posts\nmerge-sort top N]
        r2 --> r3[Post = cheap\nRead = expensive, slow]
    end
    subgraph H [Hybrid]
        h1[Normal users: push] --> h3[Read = my list ∪ celebrity posts\nmerged at read time]
        h2[Celebrities > 1M followers: don't push] --> h3
    end
```

| | Push (on write) | Pull (on read) |
|---|---|---|
| Read latency | ✓ precomputed | ✗ N fetches + merge |
| Write cost | ✗ O(followers) per post | ✓ O(1) |
| Celebrity post | 50M writes, minutes of lag | fine |
| Inactive users | wasted writes | nothing wasted |
| Freshness | eventual (seconds) | always fresh |

**Decision: hybrid.** Push for authors with < ~10k–1M followers (99.9% of accounts). For celebrities, don't fan out; at read time, fetch the user's followed-celebrities' recent posts (small set, hot, cached) and merge with the precomputed list. Also skip fan-out to users inactive > 30 days (rebuild their feed lazily on next login via pull).

Numbers: with hybrid, peak fan-out writes ≈ 5k posts/s × 200 avg = 1M/s across a Redis cluster (each node ~100k+/s → ~10–20 nodes just for this write load; fine).

## 7. Deep dive B — the fan-out pipeline

- Kafka topic `post_created` keyed by `author_id`; N partitions; fan-out workers as a consumer group.
- Worker: fetch follower IDs (paged, from follow-graph cache; 200 avg, up to 1M for "large but not celebrity" accounts), batch `LPUSH` + `LTRIM` via pipelining, 1000 per batch.
- At-least-once → idempotent: `LPUSH` of a duplicate post_id is harmless if the client dedupes, or use a ZSET keyed by post_id (score = timestamp) → naturally idempotent. Prefer ZSET.
- Backpressure: monitor consumer lag; if lag > 60 s, temporarily raise the "celebrity threshold" so fewer pushes happen (feature-flag), i.e. graceful degradation.
- Deletes/unfollows: remove from feed lists lazily (filter at read time against a small "deleted/blocked" set) rather than scanning 50M lists.

## 8. Deep dive C — ranking (if asked)

- Fetch ~500 candidates (precomputed list + celebrity merge), score with a lightweight model (recency, affinity, engagement), return top 20. Ranking service is separate; feed service calls it with a timeout and **falls back to chronological** if it's slow.
- Precompute features async; keep the online scorer cheap (< 20 ms).

## 9. Scaling & consistency notes

- Feed cache is a cache: if a node dies, rebuild that user's feed via pull on next read (slow path) — no data loss because posts are durable in the DB.
- Read-your-own-writes: after posting, insert into the author's own feed synchronously so they see it immediately.
- Media: direct upload to blob, CDN for reads; feed payload carries CDN URLs.
- Multi-region: posts DB replicated async; feed caches are per-region (rebuildable).

## 10. Wrap-up

- Metrics: feed p99, cache hit rate, fan-out lag (post → visible), Kafka lag, celebrity-merge latency.
- Degradation: ranking off → chronological; fan-out lagging → stale feeds with banner; post cache down → DB with shedding.
- SPOFs: none — Kafka/Redis/DB all clustered; API stateless.

## Deep-dive ladders (Bad → Good → Great)

**Building the feed**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Fan-out on read: query all followees' posts and merge on every load | N queries per feed load at 100k QPS; latency and DB load explode |
| 🟨 Good | Fan-out on write into per-user Redis lists via Kafka workers | O(1) reads; but celebrity posts cost millions of writes and inactive users waste work |
| 🟩 Great | Hybrid: push for normal users, pull-merge celebrities at read time; skip inactive users; ZSET for idempotent fan-out | bounded write cost, fresh reads, tolerant to duplicates/replays; degrades by raising the celebrity threshold |

**Fan-out pipeline reliability**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | API writes post then calls fan-out synchronously | slow posts; crash = lost fan-out |
| 🟨 Good | Outbox/CDC → Kafka keyed by author → worker group; at-least-once | durable, decoupled, scalable; needs idempotent feed writes |
| 🟩 Great | + lag-based backpressure, DLQ, lazy rebuild of a feed on cache loss, read-your-own-writes by inserting into the author's own list | operationally mature; feeds are a cache, never a source of truth |

## Common follow-ups

- *A user follows 5,000 people?* Pull cost grows; still fine with hybrid since their list is pushed to them.
- *Someone with 1M followers posts 100 times/hour?* Treat as celebrity (threshold by followers × post rate).
- *Instagram Stories / 24 h expiry?* Same hybrid, ZSET with TTL by score, expire on read.
- *Comments/likes counts on the feed?* Separate counter service (Redis INCR + periodic flush), eventually consistent, attached at hydration.
- *How do you handle a viral post?* Post cache hot key → replicate across cache nodes + local cache on API servers.

## Level expectations

| Mid-level (L4) | Senior (L5) | Staff (L6) |
|---|---|---|
| Posts DB + feed cache + fan-out workers; explains push vs pull | Hybrid with thresholds and numbers; Kafka keyed by author; idempotent ZSET; inactive-user skip; read-your-writes; ranking fallback to chronological | Ranking service design (candidates → features → model, timeouts), multi-region cache locality, cost per DAU, abuse/virality hot-key handling, how Twitter/Meta actually evolved this |
