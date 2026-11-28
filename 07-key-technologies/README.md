# Key Technologies — what to reach for, and what the interviewer will probe

You don't need to know 50 tools. You need ~12 well enough to (1) pick the right one with a one-phrase reason, (2) know its limits, (3) survive the follow-up "how does it actually do that?". Each entry below is written for exactly that.

Jump: [Redis](#redis) · [PostgreSQL](#postgresql) · [Cassandra / ScyllaDB](#cassandra--scylladb) · [DynamoDB](#dynamodb) · [Kafka](#kafka) · [Elasticsearch](#elasticsearch--opensearch) · [Flink](#flink--kafka-streams) · [ZooKeeper / etcd](#zookeeper--etcd) · [Temporal](#temporal--workflow-engines) · [API gateway](#api-gateway) · [S3](#s3--object-storage) · [CDN](#cdn) · [Spanner / CockroachDB](#spanner--cockroachdb) · [ClickHouse](#clickhouse--druid--pinot) · [Vector DBs](#vector-databases)

---

## Redis

**What:** in-memory data-structure server. Strings, hashes, lists, sets, sorted sets, streams, HyperLogLog, geo, bitmaps, pub/sub, Lua scripting. Single-threaded command execution → every command is atomic.

**Reach for it when:** cache; rate limiting (`INCR` + `EXPIRE`, or Lua token bucket); leaderboards (`ZADD`/`ZRANK`); feeds (lists/ZSETs); distributed lock/lease (`SET NX PX`); pub/sub for real-time fan-out; geo (`GEOADD`/`GEOSEARCH`); counters; session store; dedup sets; job queues (lists/streams).

**Numbers:** ~100k+ ops/s per node; sub-ms latency; data must fit in RAM (plan ~100 B overhead per key).

**Scaling:** Redis Cluster shards keys over 16,384 hash slots across nodes (each with replicas); multi-key ops need keys in the same slot (`{hashtag}`). Sentinel for HA failover on non-cluster.

**Limits / probes:**
- Durability is weak by default (RDB snapshots, AOF every second) → *never the source of truth for money or inventory*; derive it from the DB and rebuild on loss.
- Failover can lose the last writes; locks on a single node are best-effort (fencing tokens for correctness).
- Big keys and hot keys hurt (single-threaded): shard hot keys, avoid `KEYS *`, use `SCAN`.
- Memory eviction policy (`allkeys-lru` for a cache; `noeviction` for a store).
- Pub/sub is fire-and-forget (no persistence); Streams if you need replay.

**Say:** "Redis for the feed cache and rate limiter; it's derived data so losing it is a cache-miss storm, not data loss — I'll warm it and shed load on cold start."

---

## PostgreSQL

**What:** relational DB. ACID transactions, MVCC, B-tree (and GIN/GiST/BRIN) indexes, JSONB, PostGIS, full-text, row-level locking. (MySQL is interchangeable for interviews.)

**Reach for it when:** the default for anything with relationships, transactions, or ad-hoc queries: users, orders, bookings, metadata, inventory. Also fine for geo (PostGIS), moderate search, JSON documents.

**Numbers:** one primary: ~5–20k simple reads/s, ~1–5k writes/s sustained; multi-TB tables are fine with care. Read replicas for read scale; **sharding (Citus, Vitess-for-MySQL, app-level) for write scale.**

**Scaling path (say it in order):** indexes → connection pooling (PgBouncer) → read replicas → caching → vertical → partitioning (time) → sharding.

**Limits / probes:**
- Replication is async by default → lag, read-your-writes; sync replication costs latency.
- Write throughput ceiling of one primary; failover takes seconds (Patroni/RDS).
- Long transactions bloat MVCC; `VACUUM`; lock contention on hot rows (use conditional updates).
- Isolation levels: READ COMMITTED default; SERIALIZABLE when correctness demands.
- Schema migrations on huge tables: expand/contract, online index builds.

**Say:** "Postgres as the system of record. ~2k writes/s fits one primary with two replicas; if we 10× I'd shard by `user_id`."

---

## Cassandra / ScyllaDB

**What:** wide-column, leaderless, LSM-based store. Partition key → node (consistent hashing w/ vnodes); clustering key → sort order within the partition. Tunable consistency (ONE/QUORUM/ALL). ScyllaDB = C++ rewrite, same model, faster.

**Reach for it when:** massive write throughput, append-heavy, time-ordered data accessed by key: messages, events, activity logs, time series, sensor data, feeds-by-user. Always-on multi-DC.

**Numbers:** ~5–10k+ writes/s per node, linear scaling; p99 single-digit ms; RF=3, QUORUM reads/writes typical.

**Data modeling:** **query-first** — one table per access pattern; denormalize; partition key chooses the node, so (1) all your hot queries must include it, (2) partitions should stay < ~100 MB (bucket by time), (3) avoid hot partitions.

**Limits / probes:**
- No joins, no ad-hoc queries, limited secondary indexes (avoid), no multi-row transactions (LWT is slow Paxos).
- Last-write-wins by timestamp → clock skew can lose writes.
- Tombstones (deletes) accumulate; compaction tuning; repair needs scheduling.
- Reads of many SSTables are slower than writes.

**Say:** "Cassandra for messages: partition by `(chat_id, month)`, cluster by `message_id DESC`; 1.5M writes/s spread across ~200 nodes; QUORUM for both."

---

## DynamoDB

**What:** managed key-value/wide-column (partition key + optional sort key). Automatic partitioning, single-digit-ms latency, on-demand or provisioned capacity, global tables (multi-region), streams (CDC), TTL, conditional writes, transactions (limited).

**Reach for it when:** you want Cassandra-like access patterns without operating anything; serverless stacks; predictable latency at any scale; feature flags, sessions, carts, user profiles, event stores keyed by entity.

**Modeling:** same query-first thinking; **GSIs** for alternate access patterns (eventually consistent, extra cost); **single-table design** for related entities.

**Limits / probes:**
- Item size ≤ 400 KB; hot partition throttling (spread keys, write sharding with suffixes); scans are expensive; GSIs are eventually consistent.
- Transactions cost 2×; strongly consistent reads cost 2×; cost scales with RCU/WCU — say you'd estimate it.

**Say:** "DynamoDB for the session/cart store: key by `user_id`, TTL for expiry, streams to Kafka for analytics; conditional write for the 'claim' operation."

---

## Kafka

**What:** distributed append-only log. Topics → partitions (ordered, replicated); producers key messages → partition; consumer groups share partitions; offsets tracked by consumers; retention by time/size; compaction by key.

**Reach for it when:** event streaming between services, buffering bursts, fan-out to many consumers, replay/rebuild (search index, caches), CDC pipelines, audit logs, stream processing input.

**Numbers:** millions of msgs/s per cluster; a partition is the unit of parallelism and ordering (plan 2–4× the consumers you need); retention days–weeks (or forever with compaction).

**Guarantees:** ordering per partition; at-least-once by default; exactly-once within Kafka with idempotent producers + transactions; durability with `acks=all` and min ISR.

**Limits / probes:**
- Not a task queue: no per-message ack/visibility timeout, no priority, no delayed delivery (use SQS/RabbitMQ for those, or build with topics per priority).
- A slow consumer blocks its partition (head-of-line) → DLQ/poison-pill handling, parallel consumers per partition carefully.
- Consumer lag is the health metric; rebalances pause consumption; too many partitions hurt.
- "Millions of topics" (one per user) is a non-starter → key by user inside a shared topic.

**Say:** "Kafka topic `post_created`, keyed by `author_id`, 64 partitions, 7-day retention; fan-out, search, and analytics each as a consumer group; I'll alert on lag > 30 s."

---

## Elasticsearch / OpenSearch

**What:** distributed inverted index (Lucene) with sharding/replication, near-real-time refresh (~1 s), BM25 ranking, aggregations, geo, vector kNN. Documents are JSON.

**Reach for it when:** full-text search, faceted/filtered search, fuzzy/autocomplete (at modest scale), log analytics, geo + text together.

**Limits / probes:**
- **Never the source of truth** — feed it via CDC/events; rebuildable.
- Eventually consistent; writes are relatively expensive (segment merges); deep pagination is slow (`search_after`).
- Query is scatter-gather across shards → size shards (10–50 GB), use routing keys (tenant) to hit one shard.
- Mapping changes require reindex; hot-warm tiers for time-based data.

**Say:** "Elasticsearch fed by CDC from Postgres, routed by `tenant_id`; it lags the DB by ~1 s, which is fine for search but I won't read entitlements from it."

---

## Flink / Kafka Streams

**What:** stream processing engines: consume from Kafka, maintain keyed state (RocksDB-backed), windows (tumbling/sliding/session) on **event time** with **watermarks**, checkpoints for exactly-once, output to Kafka/DB.

**Reach for it when:** real-time aggregation (clicks per ad per minute), fraud/anomaly detection, enrichment/joins between streams, sessionization, materializing views from events, top-K/trending.

**Limits / probes:**
- State size (keep it bounded with TTLs); checkpoint duration vs throughput; late events policy (allowed lateness, side outputs).
- Hot keys → two-stage aggregation with salting.
- Exactly-once end-to-end needs transactional/idempotent sinks.
- Simpler alternative: Kafka Streams (library, no cluster) for modest needs; or just a consumer with Redis counters for a dashboard.

**Say:** "Flink keyed by `ad_id`, 1-minute tumbling windows on event time with a 2-minute watermark, idempotent upserts into ClickHouse."

---

## ZooKeeper / etcd

**What:** strongly consistent coordination stores (ZAB / Raft). Small data, linearizable reads/writes, watches, leases/ephemeral nodes, compare-and-swap.

**Reach for it when:** leader election, distributed locks with fencing, service discovery/registry, cluster membership, configuration & feature flags, shard → node assignment, "exactly one of these workers should do X".

**Limits / probes:**
- Not a database: KBs per key, thousands (not millions) of ops/s; a 3–5 node ensemble tolerates 1–2 failures.
- Lease expiry while the holder is paused → fencing tokens; watches can be missed (re-read after reconnect).
- Kafka moved from ZooKeeper to KRaft (internal Raft); Kubernetes runs on etcd.

**Say:** "Leader election via an etcd lease; the leader's writes carry the lease's revision as a fencing token."

---

## Temporal / workflow engines

**What:** durable execution: your workflow code runs with every step (activity) result persisted; crashes resume where they left off; retries, timers, signals, child workflows built in. Alternatives: AWS Step Functions (DSL), Cadence, Conductor.

**Reach for it when:** multi-step processes that span minutes to days with failures, waits, human approvals: orders, payments, onboarding, data pipelines, infra provisioning, job orchestration.

**Limits / probes:**
- Activities must be idempotent (they are retried); workflow code must be deterministic (no wall-clock/random inside).
- It's another cluster to run (or Temporal Cloud); event history size limits for very long loops (use continue-as-new).
- Overkill for a 2-step flow — a status column + retry worker is fine.

**Say:** "I'd orchestrate the order saga in Temporal: each activity idempotent, compensations as activities, a 15-minute timer for payment confirmation."

---

## API gateway

**What:** the edge: TLS termination, auth (JWT/OAuth validation), rate limiting, routing to services, request validation, caching, WAF, observability. Nginx/Envoy/Kong/AWS API Gateway/Cloudflare.

**Reach for it when:** always, as the single place for cross-cutting concerns; especially with many services or mobile clients.

**Limits / probes:** it's a hop (adds ~ms); keep it stateless; it must scale horizontally and be multi-AZ; don't put business logic in it; coarse rate limiting here, fine-grained in services.

**Say:** "Gateway does auth and per-user rate limiting; services trust the user ID it injects in a header."

---

## S3 / object storage

**What:** flat key → blob store with 11-nines durability, virtually unlimited scale, presigned URLs, multipart uploads, versioning, lifecycle tiers, event notifications, strong read-after-write consistency (now).

**Reach for it when:** any file/media/backup/dataset/log archive; data lake storage; static site hosting; cold storage for event logs.

**Limits / probes:** no partial object updates (rewrite); listing is slow at scale (keep an index in a DB); per-prefix request-rate limits (spread key prefixes); egress cost (put a CDN in front); eventual consistency for cross-region replication.

**Say:** "Direct-to-S3 uploads via presigned URLs; objects keyed by `{owner}/{file_id}`; lifecycle to infrequent access after 30 days."

---

## CDN

**What:** global edge cache + network (Cloudflare, Akamai, CloudFront, Fastly). Also: edge compute, WAF, DDoS protection, TLS, image optimization.

**Reach for it when:** static assets, media, video segments, public API responses, downloads — anything cacheable; also as the first line of DDoS defense.

**Limits / probes:** cache keys & `Vary` headers; purge latency; personalized content isn't cacheable (unless edge logic); origin shield to collapse misses; signed URLs for private content; measure hit ratio.

**Say:** "Immutable, versioned asset URLs with one-year max-age; CDN hit rate target 98%; signed URLs for private media."

---

## Spanner / CockroachDB

**What:** globally distributed SQL with strong consistency: data split into ranges, each a Raft/Paxos group; distributed transactions; Spanner uses TrueTime for external consistency.

**Reach for it when:** you need SQL + transactions + horizontal write scale + multi-region strong consistency (financial ledgers, global inventory, metadata for global products) and can pay the latency.

**Limits / probes:** cross-region commit latency (tens–hundreds of ms); hot ranges (sequential keys!); cost; not for 100µs cache-style reads.

**Say:** "If the ledger must be strongly consistent across regions I'd use Spanner/CockroachDB and accept ~100 ms commits; otherwise Postgres per region with async replication."

---

## ClickHouse / Druid / Pinot

**What:** columnar OLAP stores for real-time analytics: fast aggregations over billions of rows, time-partitioned, ingest from Kafka, sub-second group-bys.

**Reach for it when:** dashboards, ad analytics, metrics with many dimensions, top-K with filters, event analytics — anything "aggregate a lot of rows quickly".

**Limits / probes:** not for point lookups or transactions; eventual consistency on ingest; updates/deletes are awkward (append + dedupe/replace); choose partition and sort keys for your query patterns.

**Say:** "Per-minute aggregates land in ClickHouse; dashboards query it; the billing batch recomputes from raw logs."

---

## Vector databases

**What:** approximate nearest-neighbor (ANN) indexes over embeddings (HNSW, IVF): pgvector, Pinecone, Milvus, Weaviate, Elasticsearch/OpenSearch kNN, Vespa.

**Reach for it when:** semantic search, recommendations ("similar items"), RAG for LLM apps, dedup/near-dup detection, image similarity.

**Limits / probes:** recall vs latency tradeoff (ef/nprobe); filtering + ANN is hard (pre- vs post-filter); index build memory; keep metadata in the primary DB; hybrid with BM25 for exact terms; re-embedding on model change.

**Say:** "pgvector in Postgres is enough for 10M vectors; beyond that a dedicated ANN service, with hybrid BM25 + vector retrieval and a re-ranker."

---

## Quick decision map

```mermaid
flowchart TD
    Q{What is it?} -->|relational, transactions| PG[Postgres]
    Q -->|key-based, huge writes, always-on| CA[Cassandra / DynamoDB]
    Q -->|cache, counters, leaderboard, locks, pub/sub| RD[Redis]
    Q -->|events between services, replay| KF[Kafka]
    Q -->|full-text / faceted search| ES[Elasticsearch]
    Q -->|files, media| S3[S3 + CDN]
    Q -->|real-time aggregation| FL[Flink → ClickHouse]
    Q -->|coordination, leader election| ZK[etcd / ZooKeeper]
    Q -->|multi-step workflows| TP[Temporal]
    Q -->|global strong consistency + SQL| SP[Spanner / CockroachDB]
    Q -->|semantic similarity| VD[pgvector / vector DB]
```
