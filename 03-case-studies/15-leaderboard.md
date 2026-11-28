# Case Study 15 — Real-time Leaderboard (gaming / top-K)

**Why it's asked:** a sharp problem about choosing the right data structure (Redis sorted sets), then scaling it past one node, with a nice tension between exact and approximate ranking. Also the skeleton for "top sellers", "trending", "most-liked".

**Difficulty:** ★★☆ · **Level:** L4–L5 · **Time:** 30–40 min

**Patterns:** [scaling reads](../06-patterns/04-scaling-reads.md) · [scaling writes](../06-patterns/05-scaling-writes.md)

---

## 1. Requirements

**Functional**
- Players score points during matches; update their total.
- Show top-10 globally; show a player's rank and the players around them (±5).
- Monthly leaderboards (reset), optionally per-region/per-friends.

**Non-functional**
- Real-time: updates visible within ~1 s; rank queries fast (< 50 ms).
- Scale: 25M DAU, 5M concurrent, 10% win a match per minute → ~10k score updates/s; rank reads similar or higher.
- Accuracy: exact for the top-N and for a player's own rank is expected; small staleness acceptable.

**Hard part:** rank queries at scale (naive SQL `COUNT(*) WHERE score > x` is O(N) per query) and scaling past a single sorted set.

## 2. Why not SQL

`SELECT COUNT(*) FROM scores WHERE score > (SELECT score FROM scores WHERE user=?)` = full index scan per query → at 10k QPS this is dead. Materializing rank requires rewriting many rows per update. Need a structure with **O(log N) insert and rank**: a balanced BST / skip list keyed by score — which is exactly a **Redis sorted set (ZSET)**.

## 3. Core design

```mermaid
flowchart LR
    G[Game servers] -->|match result| API[Score service\nvalidate, idempotent by match_id]
    API -->|ZINCRBY lb:2026-11 user score| R[(Redis ZSET\nmonthly leaderboard)]
    API -->|durable record| DB[(Scores DB\nhistory, audit)]
    U[Client] -->|top 10 / my rank| API
    API -->|ZREVRANGE 0 9 / ZREVRANK user| R
    DB -.->|rebuild on loss| R
```

Redis commands: `ZINCRBY` (update, O(log N)), `ZREVRANGE lb 0 9 WITHSCORES` (top-10), `ZREVRANK lb user` (rank), `ZREVRANGE lb rank-5 rank+5` (neighbors). All O(log N) — 25M members is fine on one node (~25M × ~100 B ≈ 2.5 GB), 10k updates/s is ~10% of a Redis node's capacity.

Durability: Redis is a derived view; the DB (`scores(user_id, month, score)` + `match_results(match_id PK, ...)`) is the source of truth, written first (or via the outbox). Redis AOF/replica for fast recovery; full rebuild from DB if needed (25M `ZADD`s in minutes).

Idempotency: `match_id` unique in DB → a retried result doesn't double-count; only apply `ZINCRBY` after a successful insert.

## 4. Deep dive A — scaling past one Redis node

When the set no longer fits one node (500M players) or update QPS exceeds one node:

**Option 1 — shard by score range** (fixed partitions: 0–999 on shard A, 1000–1999 on B, …)
- Top-10 = query the highest shard only. Rank = count of all higher shards' sizes (`ZCARD`, cached) + rank within own shard. Updates may move a player across shards (remove + add). Skew: most players cluster in low ranges → uneven shards; choose boundaries from the score distribution and re-split occasionally.

**Option 2 — shard by user hash** (each shard a full ZSET of 1/N users)
- Updates trivially spread. Top-10 = scatter-gather top-10 from each shard and merge (N small requests). Rank = sum of `ZCOUNT score > x` over all shards — N calls per rank query; OK for modest N (≤ 16), cache aggressively.

**Pick:** hash sharding + scatter-gather for simplicity, unless rank queries dominate; then score-range sharding. State the tradeoff.

**Option 3 — approximate rank** for the long tail: exact rank for top-1000 (small ZSET replicated everywhere), **percentile estimates** for everyone else (histogram of score buckets updated by the stream; rank ≈ cumulative count of higher buckets). Users below #1000 rarely need exactness. Good senior move: exactness where it's seen, approximation where it isn't.

## 5. Deep dive B — read scaling & caching

- Top-10 is the same for everyone → compute every 1 s, cache in a key and at the CDN/edge for 1–2 s. Removes the biggest read load.
- "My rank" is per-user → hits the ZSET (O(log N), cheap); add read replicas of Redis for read scale.
- Friends leaderboard: `ZINTERSTORE` is too heavy per request; instead fetch friends' scores (`ZMSCORE`, one call) and sort client-side (friend lists are ≤ a few hundred).

## 6. Monthly reset & history

- Key per period: `lb:2026-11`. New month = new key; old key retained for history then archived to DB/cold storage and deleted from Redis. No mass reset operation needed.
- All-time board: separate ZSET updated in the same step.

## 7. Anti-cheat & correctness

- Scores come only from trusted game servers (signed), not clients. Validate plausible deltas; flag outliers to a review queue; corrections = compensating `ZINCRBY` + audit row.

## 8. Wrap-up

- Metrics: update latency (match end → visible), rank query p99, Redis memory, replication lag, rebuild time.
- Failure: Redis primary dies → replica promoted (AOF + replication; a few seconds of updates may be lost → re-apply from the DB since last checkpoint); DB down → updates buffer in a queue, leaderboard keeps serving reads.
- SPOF avoided via Redis Sentinel/Cluster; the DB is the recovery path.

## Deep-dive ladders (Bad → Good → Great)

**Rank queries**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | SQL `COUNT(*) WHERE score > x` | O(N) per query |
| 🟨 Good | Redis sorted set: `ZREVRANK`/`ZREVRANGE` | O(log N) everything; fits millions |
| 🟩 Great | + sharding (hash with scatter-gather or score ranges), exact top-K + approximate tail ranks, DB as truth with idempotent updates, cached top-10 at the edge | scales past one node without lying about accuracy where it matters |

## Common follow-ups

- *Tie-breaking?* Score is a float: `score + (1 - ts/1e13)` so earlier achievers rank higher at equal points; or composite in the DB with ZSET on an encoded value.
- *Billions of players?* Hash-shard + approximate rank + exact top-K; rank for the tail via buckets.
- *Why not a stream job (Flink) + OLAP?* Fine for dashboards; interactive "my rank" needs the O(log N) structure.
- *Top-K with heavy hitters over a stream (trending)?* Count-min sketch + min-heap of size K per window; merge windows; see [ad click aggregator](13-ad-click-aggregator.md).

## Level expectations

| Mid-level (L4) | Senior (L5) | Staff (L6) |
|---|---|---|
| Redis ZSET; top-10 and my-rank | Durability via DB + rebuild, idempotent updates by match_id, sharding choice with tradeoffs, approximate rank for the tail, monthly keys | Tie-break encoding, anti-cheat, multi-board consistency, stream-based alternatives and when they win |
