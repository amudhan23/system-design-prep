# Pattern 5 — Scaling Writes

**Recognize it:** write QPS or data volume exceeds what one node can absorb (> ~5k sustained writes/s on a relational primary, or > a few TB), or writes arrive in bursts far above the steady state (flash sales, events, telemetry).

Replication does **not** help writes. Only these do.

## The ladder

```mermaid
flowchart LR
    A["Bad: one primary,<br/>one row per event,<br/>synchronous everything"] --> B["Good: vertical scale + batching<br/>+ write-optimized store (LSM)"]
    B --> C["Good: write queue absorbs bursts;<br/>workers drain at DB speed"]
    C --> D["Great: horizontal sharding<br/>by a well-chosen key<br/>+ load shedding for overload"]
```

| Rung | How | Pick when | Watch out |
|---|---|---|---|
| **Batch & coalesce** | buffer N events / T ms then one multi-row insert; aggregate counters in memory and flush | telemetry, counters, likes, view counts | lose up to T ms on crash — acceptable for counters, not for orders |
| **Write-optimized storage** | LSM engines (Cassandra, RocksDB, ScyllaDB), time-series DBs, append-only logs | append-heavy, time-ordered data (messages, events, metrics) | read amplification, compaction, tombstones |
| **Write queue (buffer)** | API writes to Kafka (fast, durable), workers write to DB asynchronously; respond 202 | bursts above DB capacity; decoupling | the user doesn't see the write immediately (read-your-writes needs the queue position or an optimistic UI) |
| **Vertical partitioning** | split hot columns/tables into their own DB (e.g. `user_profile` vs `user_activity`) | a few tables dominate | cross-table joins become app-side |
| **Horizontal sharding** | partition rows by key across N primaries | the real answer at scale; linear write capacity | shard key choice, hotspots, cross-shard queries/transactions, rebalancing |
| **Load shedding** | reject lowest-value writes with 429/503 when saturated; prioritize | overload protection — keeps the system alive | product must tolerate "try again" |

## Choosing a shard key (the decision that matters)

Pick a key so that (1) the hottest queries hit **one** shard, (2) load is **even**, (3) data that must change together is **co-located**.

| Workload | Key | Why |
|---|---|---|
| Social app | `user_id` | "my stuff" queries are single-shard |
| Messaging | `chat_id` (+ time bucket) | a conversation's messages together, bounded partitions |
| Multi-tenant SaaS | `tenant_id` (big tenants on dedicated shards) | isolation, locality |
| Time series | `(source_id, time_bucket)` | avoid "latest shard" hotspot |
| **Never** plain timestamp or auto-increment | → all writes hit one shard |

## Hot-spot playbook

- Detect: per-shard QPS dashboard; p99 per shard.
- **Salt** the hot key (`key#0..9`), merge on read.
- Dedicated shard for whales; split the hot range; cache in front; rate-limit the abuser.

## The probes

- *IDs without a global sequence?* → Snowflake (time + worker + seq), ULID, or per-shard ranges.
- *Cross-shard transaction?* → avoid by key design; else saga; 2PC only inside a DB.
- *Rebalancing without downtime?* → fixed virtual partitions (1024) over N nodes; move whole partitions; dual-write during migration + backfill + cutover.
- *What's the write path's durability?* → `acks=all` on Kafka / fsync on WAL / replication factor ≥ 3; say your RPO.

## Used in

[Chat](../03-case-studies/04-chat-whatsapp.md) · [Uber location updates](../03-case-studies/06-uber.md) · [Ad click aggregator](../03-case-studies/13-ad-click-aggregator.md) · [Distributed KV](../03-case-studies/12-distributed-kv-store.md) · [Metrics sketch](../03-case-studies/21-quick-sketches.md) · fundamentals: [sharding](../01-fundamentals/05-database-sharding.md), [storage engines](../01-fundamentals/09-storage-engines-and-indexes.md)
