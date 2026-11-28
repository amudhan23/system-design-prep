# Pattern 4 — Scaling Reads

**Recognize it:** reads outnumber writes 10:1–1000:1 (almost every consumer product) and the database is the first thing to fall over. Latency targets are tight (< 200 ms) and some staleness is tolerable.

## The ladder

```mermaid
flowchart LR
    A["Bad: unindexed queries<br/>and JOIN-heavy reads<br/>against the primary"] --> B["Good: indexes + denormalize<br/>for the hot queries"]
    B --> C["Good: read replicas<br/>(route reads away from the leader)"]
    C --> D["Great: cache layers<br/>(in-process → Redis → CDN)<br/>+ precompute the expensive view"]
```

| Rung | Gain | Cost | Pick when |
|---|---|---|---|
| **Index + denormalize** | 10–100× on the hot query | slower writes, data duplication | always first — the cheapest 100× there is |
| **Read replicas** | N× read capacity, HA | replication lag → read-your-writes issues; writes don't scale | reads still need the DB (complex queries, freshness), moderate scale |
| **Cache (Redis)** | 10–100× cheaper reads, sub-ms | invalidation, stampedes, hot keys, memory | the same data is read repeatedly; staleness of seconds–minutes OK |
| **CDN / edge** | offload ~all bytes for static & public-dynamic | only for cacheable responses; purge latency | media, assets, public pages, anonymous API responses |
| **Precompute / materialize** | O(1) reads of expensive views (feeds, counts, top-K, dashboards) | background compute, staleness, storage | the read is expensive to compute and is read far more than it changes |

## Choosing the cache layer

| Layer | Latency | Share | Use |
|---|---|---|---|
| In-process (per server) | µs | none | tiny ultra-hot set (config, top-100 keys, feature flags) |
| Distributed (Redis/Memcached) | ~0.5 ms | all servers | default |
| CDN | ~10–30 ms from far away, but 0 origin load | global | static + public |
| DB buffer pool | hidden | — | already there; size it |

## The probes (and the answers)

| Probe | Answer |
|---|---|
| Cache invalidation | update DB → delete key (not update); TTL as backstop; versioned keys for immutable content |
| Stampede on expiry | single-flight / request coalescing; stale-while-revalidate; jittered TTLs |
| Hot key | replicate key N× with suffixes; in-process cache; request coalescing |
| Read-your-writes with replicas | read from leader for ~5 s after the user's write, or pin the user to a replica that's caught up |
| Replica lag monitoring | alert on seconds behind; shed to leader if lag > threshold (carefully) |
| Cache failure | DB must survive the miss storm: load shedding + circuit breaker; warm the cache gradually |
| Cache penetration (bogus keys) | negative caching; Bloom filter of existing keys |

## Numbers to anchor

- One Postgres primary: ~5–20k simple indexed reads/s. Redis node: 100k+ ops/s. So a 100k-QPS read path **must** have a cache or ≥ 10 replicas.
- Target hit rate 90–99%; every 1% miss at 100k QPS is 1k DB QPS.

## Used in

Everything, but especially: [News feed](../03-case-studies/03-news-feed.md) · [URL shortener](../03-case-studies/01-url-shortener.md) · [YouTube](../03-case-studies/05-youtube.md) · [Autocomplete](../03-case-studies/14-search-autocomplete.md) · [Leaderboard](../03-case-studies/15-leaderboard.md) · fundamentals: [caching](../01-fundamentals/02-caching.md), [replication](../01-fundamentals/04-database-replication.md), [CDN](../01-fundamentals/03-cdn.md)
