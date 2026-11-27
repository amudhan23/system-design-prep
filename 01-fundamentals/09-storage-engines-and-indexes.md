# Storage Engines, Indexes, and Choosing a Database

**One line:** B-trees are read-optimized, LSM-trees are write-optimized; every "SQL vs NoSQL" conversation is really about data model + consistency + access pattern + this.

## B-tree vs LSM-tree

```mermaid
flowchart LR
    subgraph BT [B-tree — Postgres, MySQL/InnoDB, SQLite]
        direction TB
        w1[Write] --> p[Find page, modify in place\n+ WAL for crash safety]
        r1[Read] --> p2[Walk tree: O log N page reads\nusually 3-4 levels]
    end
    subgraph LSM [LSM-tree — Cassandra, RocksDB, LevelDB, HBase, ScyllaDB]
        direction TB
        w2[Write] --> mem[Append to memtable in RAM\n+ WAL] --> flush[Flush as immutable SSTable]
        flush --> comp[Background compaction\nmerges SSTables]
        r2[Read] --> look[Check memtable, then\nSSTables newest→oldest\nBloom filters skip most]
    end
```

| | B-tree | LSM-tree |
|---|---|---|
| Writes | Random I/O, in place | **Sequential appends** → very fast |
| Reads | **Fast, predictable** | May check several SSTables; Bloom filters help; range reads fine |
| Write amplification | Moderate | Higher (compaction rewrites data) |
| Space | Fragmentation | Compact, good compression |
| Best for | Read-heavy OLTP, transactions | Write-heavy, time-series, logs, messages |

## Indexes

- **Primary (clustered)**: rows stored in key order (InnoDB, SQL Server). Range scans on PK are fast.
- **Secondary**: separate structure → pointer to row. Each index slows writes; "add an index" is not free.
- **Composite** index `(a, b)`: serves `WHERE a=?` and `WHERE a=? AND b=?`, not `WHERE b=?` alone (leftmost prefix).
- **Covering** index: query answered from the index alone.
- **Hash** index: equality only, O(1). **Inverted** index: full-text (see [search](12-search-and-inverted-index.md)). **Geospatial**: see [geo](13-geospatial-indexing.md).
- In sharded/NoSQL systems: a **global secondary index** (DynamoDB GSI) is a separate eventually-consistent table maintained by the DB.

## Choosing a database — the decision table

| Requirement | Pick | Why |
|---|---|---|
| Relational data, transactions, ad-hoc queries, < ~10k write QPS/shard | **Postgres / MySQL** | Default. Mature, ACID, rich indexes. Scale reads with replicas, writes with sharding (Vitess/Citus) |
| Massive write throughput, simple key-based access, always-on, linear scale | **Cassandra / ScyllaDB** | LSM, leaderless, tunable consistency. Model tables per query |
| Serverless key-value / wide-column with predictable latency | **DynamoDB** | Managed, partitioned, GSIs; pay per request |
| Flexible documents, developer speed | **MongoDB** | Document model; fine, but say *why* not Postgres JSONB |
| Caching, counters, leaderboards, pub/sub, rate limits | **Redis** | In-memory data structures |
| Full-text search, faceting, fuzzy | **Elasticsearch / OpenSearch** | Inverted index. Never the primary store |
| Time-series metrics | **InfluxDB / TimescaleDB / Prometheus** | Time-partitioned, compression, downsampling |
| Graph traversals (friends-of-friends depth 3+) | **Neo4j** or adjacency in Postgres for shallow | Only if traversal depth is the main query |
| Global strong consistency, SQL | **Spanner / CockroachDB** | Consensus per shard; pay latency |
| Blobs (images, video, files) | **S3 / GCS / Blob** | Never in the DB; store the URL/key |
| Analytics / OLAP | **BigQuery / Snowflake / ClickHouse** | Columnar; separate from OLTP via CDC |

## Data modeling idioms interviewers test

- **Denormalize for reads** in NoSQL: one table per query pattern (Cassandra "query-first design").
- **Store the derived count** (`like_count` on the post) and update via events, rather than `COUNT(*)` at read time.
- **Soft deletes + tombstones**: in LSM stores a delete is a write; mass deletes cause tombstone bloat.
- **Wide rows / time buckets**: `partition = (chat_id, day)` so one chat doesn't grow a partition unbounded.
- **Pagination**: cursor (`WHERE id < last_id ORDER BY id DESC LIMIT 20`), never `OFFSET` at scale.

## In the interview, say

- "Postgres for users/orders — relational, transactional, ~2k write QPS fits one leader with replicas."
- "Messages go to Cassandra: write-heavy, append-only, partition by `chat_id`, cluster by `message_id` — LSM makes writes sequential."
- "Media in S3; the DB stores the key. Search in Elasticsearch fed by CDC — it's never the source of truth."
- "I'll add a composite index on `(user_id, created_at)` for the timeline query; that's the one hot query."
