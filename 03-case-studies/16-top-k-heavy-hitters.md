# Case Study 16 — Top-K / Heavy Hitters (YouTube Top-K, trending hashtags, most-played songs)

**Why it's asked:** "Top 100 most viewed videos in the last hour / day / all-time" looks easy and isn't. It tests the tension between **exact vs approximate**, windowed aggregation, hot keys, and combining a fast path with a correct path. Favorite at Google, Meta, Amazon.

**Difficulty:** ★★★ · **Level:** L5 · **Time:** 45 min

**Patterns:** [scaling writes](../06-patterns/05-scaling-writes.md) · [scaling reads](../06-patterns/04-scaling-reads.md) · stream aggregation ([ad clicks](13-ad-click-aggregator.md))

---

## 1. Requirements

**Functional**
- Ingest view events `{video_id, ts}`.
- Query: top-K (K ≤ 1000) videos by view count for a window: last 1 min, 1 hour, 1 day, all-time. Optional: arbitrary time range.

**Non-functional**
- 1M events/s (100B/day); result freshness ≤ ~1 min for short windows.
- Query latency < 100 ms (it's a page load).
- Precision: **exact for all-time and day** (creator payouts/charts); **approximate OK for the 1-minute trending** window — say you'll ask.
- Highly available, horizontally scalable.

**Hard parts:** 100B events/day is too many to count exactly in real time on one node; sliding windows over huge key spaces; hot videos.

## 2. Estimates

- 1M events/s × ~50 B = 50 MB/s ingest — Kafka handles it trivially; 4.3 TB/day raw.
- Distinct videos viewed per day: ~100M. Exact per-video counts = 100M × (id 8 B + count 8 B) ≈ 1.6 GB — **fits in memory on one machine** per time bucket. The pressure is the *update rate*, not the size.
- Top-K result is tiny (1000 × 16 B) → cache everywhere.

## 3. API

```
GET /v1/top?window=1m|1h|1d|all&k=100   → {items:[{video_id, count}], as_of}
```

## 4. The two architectures (and why you need both)

```mermaid
flowchart LR
    E[View events] --> K[[Kafka\npartition by video_id]]
    K --> FAST[Fast path: stream job\ncount-min sketch + min-heap per 1-min window\napproximate top-K]
    K --> S3[(Raw events → object storage\nhour partitions)]
    S3 --> SLOW[Slow path: MapReduce / Spark\nexact counts per hour/day\nmerge → exact top-K]
    FAST --> SVC[Top-K service\n+ cache]
    SLOW --> SVC
    C[Client] --> SVC
```

**Fast path** answers "trending in the last 1–60 min" within seconds, approximately. **Slow path** answers "top of the day/all-time" exactly, within an hour. Lambda architecture; say you'd prefer kappa (replay from Kafka) if retention permits.

## 5. Deep dive A — the fast path

**Count-min sketch** per window: a `d × w` matrix of counters (e.g. 4 × 10,000 = 40k ints = tiny); each event increments `d` cells via `d` hash functions; estimate = min of its cells (overestimates, never underestimates). Alongside it, a **min-heap of size K** of candidate videos: on each event, estimate the count; if > heap min, insert/update. Memory is O(w × d + K) regardless of how many distinct videos exist — that's the point.

Parallelism: Kafka partitioned by `video_id` → each stream task computes a *local* sketch + top-K for its partition → a merger takes the union of local top-Ks (K from each of N partitions = N×K candidates) and re-sorts. Correct because a global top-K element must be in some partition's local top-K. Sketches are mergeable (cell-wise add) too.

**Windows:** tumbling 1-minute buckets stored (sketch + heap) per minute; "last hour" = merge 60 one-minute heaps' candidates and re-count them against the merged sketches. For exactness in short windows you can keep exact hash maps if distinct keys per minute are modest (~1M) — mention the choice.

**Output:** every few seconds, publish the current top-K per window to Redis (`topk:1m`, `topk:1h`) → the service reads one key.

## 6. Deep dive B — the slow (exact) path

- Raw events written to object storage in hourly files by a Kafka connector.
- Hourly batch: `GROUP BY video_id` → exact counts per hour → stored as `(hour, video_id, count)` in a wide-column store (and a per-hour top-K file).
- Daily / all-time: sum hourly counts (all-time = maintain a running total table updated hourly) → exact top-K.
- Arbitrary ranges (`from–to`): sum the hourly tables for the range — exact but O(hours × videos); precompute daily/monthly rollups to bound the work. If arbitrary ranges must be fast, admit the limit: "I'd return exact for aligned windows and approximate for arbitrary ones."
- Backfill/recompute is trivial because raw data is immutable.

## 7. Deep dive C — hot keys & scaling the stream

- One viral video = 30% of all events → one Kafka partition hot. For counting that's a single task doing 300k/s — fine for a sketch increment (cheap), but to be safe **two-stage**: partition by `hash(video_id, salt 0..9)` first stage → partial counts → second stage merges per video. Since sketches and top-K lists merge, this is natural.
- Exactly-once: the fast path is approximate anyway — at-least-once with small over-count is acceptable; the slow path dedupes by event ID if events carry one (bots, retries).

## 8. Serving

- Service reads `topk:{window}` from Redis (precomputed), hydrates titles from a metadata cache, returns. Cache at the CDN for 5–10 s — the result is identical for everyone.
- Per-region or per-category top-K: run the same pipeline keyed by `(region, video_id)`; the sketch count multiplies by regions — still small.

## 9. Wrap-up

- Metrics: Kafka lag, sketch error rate (compare fast vs slow on past windows — a great self-check), top-K staleness, batch job duration.
- Degradation: stream job down → serve last known top-K with "as of" timestamp; batch late → yesterday's exact chart stays up.
- Honest tradeoff to state: approximate + fast for trending, exact + slower for charts; combine at the API by window.

## Common follow-ups

- *Why not just Redis `ZINCRBY` per event?* → 1M ops/s onto a single sorted set is beyond one node and a hot key by definition; shard by video then merge — which is the two-stage design again, minus windowing. Works at 10× smaller scale; say so.
- *Why count-min and not a hash map?* → bounded memory regardless of cardinality, mergeable, cheap; the error is tunable (ε, δ) and only overestimates.
- *Trending vs most viewed?* → trending = rate of change: compare count in the last 10 min vs the previous hour (or exponential decay); same pipeline, different score.
- *Top-K per user (personalized)?* → different problem: feed ranking, not heavy hitters.

## Level expectations

| Mid-level | Senior | Staff |
|---|---|---|
| Kafka → counting service → Redis sorted set; identifies exact vs approximate | Fast/slow split; count-min + heap; partition-merge correctness; hot video handling; precise about which windows are exact | Discusses error bounds, kappa vs lambda cost, self-validation of the sketch against batch, per-region variants, and what to pre-aggregate for arbitrary ranges |
