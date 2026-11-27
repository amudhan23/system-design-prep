# Database Sharding (Partitioning)

**One line:** split one logical dataset across many machines so that each holds a slice. Replication copies data; sharding divides it. You shard when **one machine can't hold the data or serve the writes**.

```mermaid
flowchart LR
    App[App / router] -->|user_id % 4 = 0| S0[(Shard 0)]
    App -->|= 1| S1[(Shard 1)]
    App -->|= 2| S2[(Shard 2)]
    App -->|= 3| S3[(Shard 3)]
    S0 --- R0[(replica)]
    S1 --- R1[(replica)]
    S2 --- R2[(replica)]
    S3 --- R3[(replica)]
```

(Each shard is itself replicated — sharding and replication compose.)

## Choosing the shard key — the whole game

Pick a key such that (1) the vast majority of queries hit **one** shard, (2) load spreads **evenly**.

| Key | Good | Bad |
|---|---|---|
| `user_id` (social app) | User's own data is co-located; "my posts/my settings" hit one shard | "All posts about topic X" is a scatter-gather |
| `chat_id` (messaging) | A conversation's messages are together, ordered | A giant group chat is a hot shard |
| `timestamp` | Range queries by time are fast | **All writes go to the newest shard** — hotspot. Fix: prefix with a hash or tenant |
| `country` | Data locality | Wildly uneven (US vs Iceland) |
| `hash(item_id)` | Even | Can't range-scan |

## Hash vs range partitioning

| | Hash | Range |
|---|---|---|
| Distribution | Even | Can be skewed; needs rebalancing of ranges |
| Range queries | ✗ (scatter) | ✓ (one or few shards) |
| Adding shards | Use [consistent hashing](07-consistent-hashing.md) to avoid remapping everything | Split a range |
| Examples | Cassandra (Murmur3 on partition key), Dynamo | HBase, Bigtable, CockroachDB, MongoDB (ranged) |

Compound trick (Cassandra): **partition key** (hashed → which node) + **clustering key** (sorted within the partition). E.g. `(chat_id) , (message_ts)` → one chat on one node, messages sorted by time. This is the pattern for most "feed-like" data.

## Hotspots

- A celebrity, a viral post, a flash-sale SKU → one shard gets all the traffic.
- Fixes: **salt** the key (`item_123_<0..9>`, spreads across 10 shards, read all 10 and merge), cache the hot entity in front, split the hot partition, or move hot tenants to dedicated shards.

## Rebalancing

- **Fixed number of virtual partitions** (e.g. 1024 partitions over 8 nodes; add a node → move whole partitions, not rehash rows). This is how Kafka/Cassandra/Elasticsearch do it.
- Consistent hashing with virtual nodes → adding a node moves ~1/N of the keys.
- Avoid `key % N` — adding a node remaps almost everything.

## Routing: who knows where a key lives?

1. **Client / app library** knows the mapping (Cassandra drivers are token-aware).
2. **Router/proxy tier** (Vitess for MySQL, Citus coordinator, MongoDB mongos).
3. **Any node** can forward (Dynamo-style gossip).

The mapping itself lives in a coordination service (ZooKeeper/etcd) or gossip.

## What you lose when you shard

- **Cross-shard joins** → denormalize, or do joins in the app, or keep a search index.
- **Cross-shard transactions** → avoid by key design; else 2PC / sagas (see [distributed transactions](15-distributed-transactions.md)).
- **Global unique IDs** → can't use one auto-increment. Use UUIDs/ULIDs, Snowflake IDs (timestamp + machine + seq), or ID-range allocation per shard.
- **Global secondary indexes** → either local per shard (scatter-gather on read) or a separately maintained global index (async, eventually consistent).

## In the interview, say

- "Shard by `user_id` because every hot query is 'this user's X'. 1024 virtual partitions over N nodes so rebalancing moves whole partitions."
- "Cassandra with partition key `chat_id` and clustering key `message_id` (time-ordered) — one partition per chat, messages sorted."
- "Timestamp as the key would hotspot the latest shard; I'll hash-prefix it."
- "IDs are Snowflake-style so they're unique across shards and roughly time-sortable."
- "Cross-shard queries ('all posts with hashtag X') go to a separate search index, not the sharded DB."
