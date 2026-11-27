# Tradeoffs Cheat Sheet

Interviewers score *judgment*: "X over Y **because** [property of this system]". Each row below is a decision you should be able to make in one sentence with a reason. Print this.

## Data

| Decision | Choose A when | Choose B when |
|---|---|---|
| **SQL (Postgres/MySQL)** vs **NoSQL (Cassandra/Dynamo)** | relational data, transactions, ad-hoc queries, moderate write rate | simple key-based access, massive writes, linear scale, always-on, schema flexibility |
| **Normalize** vs **Denormalize** | write-heavy, data integrity, small scale | read-heavy; one table per query; avoid joins across shards |
| **B-tree** vs **LSM** store | read-heavy, point & range reads, predictable latency | write-heavy, append-only, time-series, logs |
| **Hash** vs **Range** partitioning | even distribution, point lookups | range scans by key (time, alphabetical), locality |
| **Replicate** vs **Shard** | need availability / read scale, data fits one node | writes or data exceed one node |
| **Sync** vs **Async** replication | zero data loss on failover (money) | write latency & availability matter more; accept small loss window |
| **Single-leader** vs **Multi-leader** vs **Leaderless** | transactions, simplicity | multi-region writes w/ region-local data | max availability/throughput, tunable consistency |
| **Strong** vs **Eventual** consistency | money, inventory, uniqueness, locks | feeds, counts, search, analytics, notifications |
| **Cursor** vs **Offset** pagination | always at scale | tiny admin tables only |
| **Auto-increment** vs **UUID/Snowflake** IDs | single DB, need compact sortable | sharded, generated client-side, time-sortable (Snowflake/ULID) |
| **Store derived count** vs **compute on read** | high read rate (likes, followers) | rarely read, must be exact |
| **Soft delete** vs **Hard delete** | audit, undo, referential safety | privacy/GDPR, storage |

## Caching & delivery

| Decision | Choose A when | Choose B when |
|---|---|---|
| **Cache-aside** vs **Write-through** | default; tolerate brief staleness | read-right-after-write, cache must match DB |
| **TTL** vs **explicit invalidation** | simplicity, bounded staleness OK | correctness on update matters (do both) |
| **Local (in-process)** vs **Distributed (Redis)** cache | tiny hot set, hot keys, latency µs | shared across instances, larger set |
| **Redis** vs **Memcached** | data structures, persistence, pub/sub | simple KV, multi-threaded throughput |
| **Push CDN** vs **Pull CDN** | big known-ahead content | long tail, simplicity |
| **Precompute (fan-out on write)** vs **Compute on read** | reads ≫ writes, small fan-out | huge fan-out (celebrities), writes ≫ reads, inactive users |
| **Hybrid fan-out** | — the usual right answer for feeds: push for normal users, pull for celebrities |

## Communication

| Decision | Choose A when | Choose B when |
|---|---|---|
| **Sync (RPC)** vs **Async (queue)** | caller needs the result now, simple | long/slow/bursty work, decoupling, fan-out, retry |
| **REST** vs **gRPC** | public API, browsers | internal, typed, streaming, performance |
| **Polling** vs **Long polling** vs **SSE** vs **WebSocket** | rare updates, simplicity | near-real-time, simple | server→client streams | bidirectional low-latency |
| **Queue (SQS/Rabbit)** vs **Log (Kafka)** | task queue, one consumer per message | fan-out to many consumers, replay, ordering per key, high throughput |
| **At-most-once** vs **At-least-once** vs **"Exactly-once"** | lossy OK (metrics) | default; consumers idempotent | at-least-once + idempotent consumer |
| **Choreography** vs **Orchestration** (sagas) | few steps, loose coupling | many steps, need visibility, compensation logic |
| **2PC** vs **Saga** | inside one DB system | across services (almost always) |
| **Pessimistic lock** vs **Optimistic (version)** | high contention, short critical section | low contention, no locks across network |

## Architecture

| Decision | Choose A when | Choose B when |
|---|---|---|
| **Monolith** vs **Microservices** | small team, early, simplicity (say this — it's a senior answer) | independent scaling/deploys, org size, clear bounded contexts |
| **Stateless** vs **Stateful** servers | always for API tier | WebSockets, in-memory game/collab state (with registry + failover plan) |
| **Scale up** vs **Scale out** | quick win, simplicity, stateful DBs | beyond one machine, fault tolerance |
| **Build** vs **Buy/managed** | core differentiator, cost at huge scale | everything else (say "I'd use managed Kafka/RDS unless cost says otherwise") |
| **Multi-region active-active** vs **Active-passive** | global users, region-local data, highest availability | simpler, strong consistency, lower cost |
| **Availability** vs **Consistency** (per feature!) | user-facing reads, feeds | money, inventory, auth |
| **Latency** vs **Throughput** | interactive paths (p99) | batch/async pipelines |

## Numbers that justify choices (say these)

- "Reads 100:1 over writes → cache + replicas, fan-out on write."
- "5k write QPS → one Postgres leader is at its limit → shard or move to Cassandra."
- "1 PB/year of media → object storage + CDN, never the DB."
- "p99 < 100 ms and cross-region is ~70 ms → serve from local region, async replicate."
- "Celebrity with 50M followers → fan-out on write is 50M writes per post → hybrid."
- "200M concurrent connections ÷ 500k per box → 400 WebSocket gateways → need a registry."
