# Case Study 13 — Ad Click Aggregator (real-time analytics / metrics pipeline)

**Why it's asked:** the canonical streaming problem (Alex Xu Vol 2 ch. 6). Tests stream processing, exactly-once accounting of money-relevant events, time windows, late data, and the lambda/kappa split between real-time and correct. Same skeleton as "design a metrics system", "top-K trending hashtags", "real-time dashboard".

**Difficulty:** ★★★ · **Level:** L5 · **Time:** 45 min

**Patterns:** [scaling writes](../06-patterns/05-scaling-writes.md) · [long-running tasks](../06-patterns/02-long-running-tasks.md)

---

## 1. Requirements

**Functional**
- Ingest click events `{ad_id, user_id, ts, ip, ...}` at high volume.
- Query: clicks for `ad_id` in the last M minutes (M ≤ 60), and top-100 ads by clicks in the last M minutes; filters (country, device).
- Data used for **billing** → correctness matters; also for a near-real-time dashboard.

**Non-functional**
- 10k clicks/s avg, 50k/s peak (1B/day). Latency: results within ~1 minute (near real-time).
- **Correctness**: no double counting, no lost clicks (money). Handle late/out-of-order events and dedup (bots, retries).
- Scalable, fault-tolerant, and the raw data must be kept for reprocessing/audits.

**Hard parts:** exactly-once-ish aggregation with late events; hot ads (one ad gets 50% of clicks); reconciling real-time with batch for billing.

## 2. High-level design

```mermaid
flowchart LR
    SDK[Ad SDK / log servers] --> K1[[Kafka: raw_clicks\npartition by ad_id]]
    K1 --> ST[Stream aggregator\nFlink / Kafka Streams\n1-min windows, dedup]
    ST --> K2[[Kafka: aggregated]]
    K2 --> OLAP[(Aggregate store\nClickHouse / Druid / Cassandra\nkeyed by ad_id, minute)]
    K1 --> RAW[(Raw click archive\nobject storage, partitioned by hour)]
    RAW --> BATCH[Nightly batch recompute\nSpark] --> OLAP
    OLAP --> Q[Query service\n+ cache] --> D[Dashboard / billing]
```

Lambda flavor: a streaming path for freshness and a batch path (from the immutable raw log) for correctness; batch results overwrite streaming results for billing. Kappa alternative: replay Kafka with retention ≥ 7 days instead of a separate batch stack — say you'd pick kappa if Kafka retention is affordable.

## 3. Deep dive A — the aggregation stream

- **Partition by `ad_id`** so one worker sees all clicks for an ad → windowed counts need no cross-worker merge.
- **Window**: tumbling 1-minute windows keyed by `(ad_id, country, device)`; emit per-minute counts; larger windows (5/60 min) are sums of minutes at query time.
- **Event time, not processing time**: use the click's `ts`; **watermarks** (e.g. "we assume no events arrive more than 2 minutes late"); allow late events up to 10 minutes with updates to the emitted window (upsert into the aggregate store); very late ones go to the batch recompute.
- **Dedup**: clicks have a client-generated `click_id`; keep a per-partition set of recent IDs in Flink state (RocksDB-backed) with TTL ~10 min → drop duplicates (SDK retries, double-clicks). Fraud/bot filtering is a separate stage (rules + model) that tags rather than drops.
- **Exactly-once**: Kafka → Flink → Kafka with checkpointed state and transactional sinks gives effectively-once for the stream; for the aggregate store, make writes **idempotent upserts** keyed by `(ad_id, minute, dims)` so replays overwrite rather than add.

## 4. Deep dive B — hot keys (one ad gets most clicks)

- Partition by `ad_id` alone means one partition/worker gets 25k/s. Fine for counting (a single Flink task can do 100k+/s), but if not: **two-stage aggregation** — key by `(ad_id, random salt 0..15)` for the first minute-window stage, then a second stage sums the 16 partial counts per `(ad_id, minute)`. Classic trick; say it.
- Hot *read* (dashboard for the viral ad): cache the query result for ~5 s.

## 5. Deep dive C — storage & queries

- Aggregate store needs: fast upsert by key, range query by time per ad, top-K per time range with filters. Options:
  - **Cassandra**: `PK (ad_id, minute)` → per-ad time range is one partition range — perfect for "clicks for ad X last M minutes"; top-K needs a separate precomputed table per minute (`PK (minute) , clustering (count DESC, ad_id)`) maintained by the stream job.
  - **OLAP (ClickHouse/Druid/Pinot)**: columnar, handles arbitrary slice/dice and top-K with filters; this is what ad-tech actually uses for dashboards. Pick this if filters are rich.
- Top-100 in last M minutes: precompute per-minute top-K lists (heavy-hitters via count-min sketch + heap if cardinality is huge) and merge M of them at query time; or let the OLAP store compute it (fast enough at per-minute granularity).
- Retention: minute-level for 30 days, hourly for 1 year, raw logs in cold storage for 2 years (audit).

## 6. Deep dive D — correctness for billing

- Raw clicks are immutable in object storage (hour partitions, written by a Kafka connector). This is the source of truth.
- Nightly (or hourly) batch recompute from raw → overwrites the aggregate table for that period; billing reads only finalized periods (e.g. up to yesterday).
- Reconciliation job compares stream vs batch counts; alert if divergence > 0.1%.
- Schema evolution: events versioned (protobuf/Avro + schema registry).

## 7. Wrap-up

- Metrics: Kafka lag, Flink checkpoint duration/failures, watermark lag (how late is "now"), late-event rate, dedup rate, query p99, stream-vs-batch divergence.
- Degradation: Flink down → Kafka buffers (retention), dashboards go stale with a "delayed" banner, billing unaffected (batch); aggregate store slow → serve cached results.
- Scaling: Kafka partitions = max stream parallelism; choose 64–256 upfront.

## Deep-dive ladders (Bad → Good → Great)

**Counting correctly**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | `UPDATE counts SET n=n+1` per click | hot rows; no event time; no replay |
| 🟨 Good | Kafka → stream job with 1-min windows → aggregate store | scalable, near real-time |
| 🟩 Great | + event time + watermarks, dedup by click_id, idempotent upserts, two-stage hot-key aggregation, raw log + batch recompute for billing, reconciliation | money-grade correctness with freshness |

## Common follow-ups

- *Why not count directly in Redis (`INCR`)?* Works for a dashboard, but no event-time semantics, no replay, no exactly-once; fine as a *fast path* in front of the real pipeline.
- *Top-K trending hashtags / YouTube "trending"?* Same pipeline; key = hashtag; heavy-hitters sketch for huge key spaces; decay function for trendiness.
- *Metrics system (Datadog/Prometheus)?* Same shape; time-series store with downsampling; pull vs push collection; cardinality explosion as the hot problem.

## Appendix — the 2026 "AI" variant: design an LLM inference/serving platform

Interviewers increasingly ask this. Same muscles: queue + batching, streaming, caching, hot-spot isolation.

```mermaid
flowchart LR
    C[Clients] --> GW[API gateway\nauth, per-tenant token-based rate limit]
    GW --> R[Router\nmodel/version, priority]
    R --> SC[(Semantic / exact cache\nprompt hash → response)]
    R --> Q[[Request queue per model\npriority lanes]]
    Q --> B[Batcher\ncontinuous batching]
    B --> GPU1[GPU pod\nmodel A] & GPU2[GPU pod\nmodel A] & GPU3[GPU pod\nmodel B small]
    GPU1 & GPU2 -->|SSE token stream| C
    R -. latency SLO at risk .-> GPU3
    G[Guardrails\npre/post filters] --- GW
    GPU1 & GPU2 & GPU3 -.-> OBS[Metrics: TTFT, tokens/s,\nqueue depth, GPU util]
```

Key points to say: tokens are the unit of cost/rate limiting (not requests); **time-to-first-token** and tokens/s are the SLOs; continuous batching keeps GPUs busy; KV-cache memory bounds concurrency per GPU; autoscale on queue depth (GPU pods take minutes to start → keep a warm pool); fall back to a smaller model under pressure; cache repeated prompts (exact + embedding-similarity with a threshold); guardrails as cheap separate stages; multi-tenant isolation via per-tenant quotas and priority lanes; log prompts/outputs with PII controls for evaluation.

## Level expectations

| Mid-level (L4) | Senior (L5) | Staff (L6) |
|---|---|---|
| Kafka + consumer + counters; dashboard | Event-time windows, watermarks, dedup, exactly-once-ish sinks, hot keys, lambda/kappa decision, store choice for top-K | Error budgets between stream and batch, late-data policy design, schema evolution, cost of retention, LLM-serving variant fluency |
