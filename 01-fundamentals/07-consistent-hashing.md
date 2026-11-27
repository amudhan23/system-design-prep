# Consistent Hashing

**One line:** map both keys and servers onto a ring so that adding or removing a server only moves ~1/N of the keys, instead of nearly all of them (as `hash % N` would).

> Animated version: [`diagrams/gifs/consistent-hashing.gif`](../diagrams/gifs/consistent-hashing.gif)

## The problem

With 4 cache nodes and `node = hash(key) % 4`, adding a 5th node changes the result for ~80% of keys → massive cache miss storm, or (for a DB) a massive data migration.

## The ring

```mermaid
flowchart TB
    subgraph ring [Hash ring 0 .. 2^32]
        direction LR
        A((Node A\n@ 0x1000)) --> B((Node B\n@ 0x5000)) --> C((Node C\n@ 0x9000)) --> D((Node D\n@ 0xD000)) --> A
    end
    k1["key user:42<br/>hash 0x3A00"] -.->|walk clockwise| B
    k2["key user:7<br/>hash 0xB100"] -.-> D
    k3["key user:99<br/>hash 0xF200"] -.->|wraps| A
```

1. Hash each server to a point on the ring (0..2^32).
2. Hash each key to a point; walk clockwise; the first server you hit owns it.
3. **Add node E at 0x7000:** only keys in (0x5000, 0x7000] move from C to E. Everything else untouched.
4. **Remove B:** only B's keys move (to C). 

## Virtual nodes (vnodes)

With few physical nodes, ring segments are uneven and removing one node dumps all its load on one neighbor. Fix: each physical node gets **100–200 virtual points** on the ring. Load evens out statistically; a removed node's keys spread across *all* others; heterogeneous nodes get more vnodes.

```mermaid
flowchart LR
    subgraph ring2 [Ring with vnodes]
        direction LR
        a1((A1)) --> b1((B1)) --> a2((A2)) --> c1((C1)) --> b2((B2)) --> c2((C2)) --> a3((A3)) --> a1
    end
```

## Replication on the ring

Store each key on its owner **and the next N−1 distinct physical nodes** clockwise (the "preference list"). That's how Dynamo/Cassandra get N=3 replicas with no central coordinator.

## Where it's used

- Distributed caches (Memcached clients, Redis Cluster uses 16384 fixed hash slots — same idea), Cassandra/Dynamo/Riak partitioning, load balancers for sticky sessions, Chord DHT, CDN request routing, Kafka? (no — fixed partitions, but same principle for consumer assignment).

## Alternatives worth naming

- **Fixed partitions / hash slots**: pre-create 1024 or 16384 partitions, assign partitions → nodes via a table. Simpler, explicit rebalancing. (Redis Cluster, Kafka, Elasticsearch, Cassandra with vnodes effectively.)
- **Rendezvous (HRW) hashing**: for each key, score every node, pick the max. No ring; also minimal disruption; simpler for small N.
- **Jump consistent hash** (Google): O(1) memory, but nodes are numbered, so removal is only cheap from the end.

## In the interview, say

- "The cache tier uses consistent hashing with ~150 virtual nodes per server, so adding a server only invalidates ~1/N of keys."
- "Same ring gives me replication: each key is stored on its owner and the next two nodes."
- "A hot key is still one point on the ring — consistent hashing doesn't fix hot keys; I'd replicate/salt that key separately."
- "Redis Cluster does this with 16k hash slots; Cassandra with vnodes."
