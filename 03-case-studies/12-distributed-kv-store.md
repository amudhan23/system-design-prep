# Case Study 12 — Distributed Key-Value Store (Dynamo / Cassandra-like)

**Why it's asked:** Google and Amazon love "now build the thing you'd normally use". This is the Dynamo paper as an interview: partitioning, replication, consistency, failure detection, and the write/read path of a storage node. If you can give this answer, every "which database" conversation in other interviews gets easier.

**Difficulty:** ★★★ · **Level:** L5–L6 · **Time:** 45–60 min

**Patterns:** [scaling writes](../06-patterns/05-scaling-writes.md) · [consistency & CAP](../01-fundamentals/06-consistency-and-cap.md)

---

## 1. Requirements

**Functional**
- `put(key, value)`, `get(key)`, `delete(key)`; values up to ~1 MB; keys are opaque bytes.
- (Optional) TTL, range scans within a partition.

**Non-functional**
- **Highly available & partition-tolerant** (AP by default) with **tunable consistency** (clients choose).
- Scalable horizontally (add nodes with minimal data movement); no single point of failure.
- Low latency (p99 < 10 ms single-DC); durable (survive node loss).

**Hard parts:** partitioning + replication with no coordinator; consistency/conflict handling; failure detection and recovery; the single-node storage engine.

## 2. High-level architecture

```mermaid
flowchart LR
    C[Client library\ntoken-aware] -->|get/put| N1[Node 1\ncoordinator for this req]
    subgraph ring [Nodes on a consistent-hash ring, no leader]
        N1 <--> N2[Node 2]
        N2 <--> N3[Node 3]
        N3 <--> N4[Node 4]
        N4 <--> N1
    end
    N1 -->|replicate to N=3\nowner + next 2| N2 & N3
    N1 -. gossip: membership,\nfailure detection .- N2 & N3 & N4
```

Every node is identical: it can coordinate any request, stores its partitions, gossips membership. (This is Cassandra/Dynamo/Riak. The alternative "coordinator + shards with Raft per shard" is CockroachDB/TiKV — mention it as the CP option.)

## 3. Deep dive A — partitioning & replication

- **Consistent hashing with virtual nodes** (see [fundamentals](../01-fundamentals/07-consistent-hashing.md)): `hash(key)` → position on ring → owner = next node clockwise. 128–256 vnodes per physical node for balance.
- **Replication factor N=3**: store on the owner and the next N−1 *distinct physical* nodes (skip vnodes of the same machine; rack/AZ-aware so replicas land in different failure domains).
- **Adding a node**: it takes over ranges from its ring neighbors — streams ~1/N of data; no global reshuffle. Removing: its ranges go to successors.
- Membership via **gossip** (every second each node exchanges state with a few random peers; converges in O(log N) rounds); the ring is known to all nodes and to the client library (token-aware routing avoids an extra hop).

## 4. Deep dive B — consistency: quorums, versions, conflicts

```mermaid
sequenceDiagram
    participant Cl as Client
    participant Co as Coordinator
    participant A as Replica A
    participant B as Replica B
    participant Cc as Replica C
    Cl->>Co: put(k, v)  [W=2]
    Co->>A: write(k, v, version)
    Co->>B: write
    Co->>Cc: write
    A-->>Co: ack
    B-->>Co: ack
    Co-->>Cl: OK (2 of 3)
    Note over Cc: slow/down - gets it later via hinted handoff / repair
    Cl->>Co: get(k)  [R=2]
    Co->>A: read
    Co->>B: read
    A-->>Co: (v, ver)
    B-->>Co: (v, ver)
    Co-->>Cl: newest version
```

- **W + R > N** → read and write quorums overlap → a read sees the latest acknowledged write (sloppy quorums and failures make this "mostly" — be honest). N=3, W=2, R=2 is the usual default; W=1 for fast writes; R=1 for fast reads; W=3 for strong-ish.
- **Versioning**: each write carries a version. Simplest: **last-write-wins by timestamp** (Cassandra) — simple, loses concurrent writes, depends on clocks. Better: **vector clocks / version vectors** (Dynamo) — detect concurrent versions; return siblings to the client to merge (shopping-cart merge). Say which you choose and why: LWW for simplicity unless the app needs merges.
- **Read repair**: coordinator notices a replica returned a stale version → writes the newest back to it asynchronously.
- **Anti-entropy**: replicas periodically compare **Merkle trees** of their key ranges and sync differing subtrees — fixes drift from missed writes without scanning everything.
- **Hinted handoff**: if a replica is down during a write, another node stores a "hint" and delivers it when the replica returns (sloppy quorum keeps writes available).
- **Deletes = tombstones** (so a delete propagates and isn't resurrected by anti-entropy); garbage-collected after `gc_grace` (e.g. 10 days). Tombstone bloat is a real operational problem — mention it.

## 5. Deep dive C — failure detection & recovery

- **Gossip + phi-accrual failure detector**: each node tracks heartbeat intervals from peers and computes a suspicion level; adaptive to network conditions (vs a fixed timeout).
- Temporary failure → hinted handoff; permanent → operator (or auto) removes node → its ranges rebalanced; data re-replicated from the remaining replicas to restore N.
- Coordinator failure mid-request → client retries another node (requests are idempotent given versions).
- Network partition → each side keeps serving (AP); after healing, anti-entropy + conflict resolution converge.

## 6. Deep dive D — the storage engine on one node

```mermaid
flowchart LR
    W[write] --> WAL[Commit log\nappend, fsync] --> MT[Memtable\nsorted in RAM]
    MT -->|full| SST1[SSTable 1\nimmutable, sorted]
    MT -->|later| SST2[SSTable 2] 
    SST1 & SST2 -->|compaction| SST3[Merged SSTable]
    R[read] --> MT
    R --> BF[Bloom filters\nper SSTable] --> SST1 & SST2
```
LSM-tree: writes are sequential (commit log + memtable); reads check memtable then SSTables newest-first, skipping via Bloom filters and sparse indexes; compaction merges and drops overwritten/tombstoned data. Choose LSM because the workload is write-heavy and we want cheap sequential I/O. (B-tree would be the read-heavy alternative.) See [storage engines](../01-fundamentals/09-storage-engines-and-indexes.md).

## 7. Client API & extras

- `get/put/delete` with per-request consistency level; conditional put (`if version = x`) for CAS where needed (needs a lightweight transaction — Paxos round among replicas; Cassandra LWT; expensive, use sparingly).
- Large values → chunk or store in blob storage and keep a pointer.
- TTL per key; range scans within a partition via clustering keys (wide-column extension).

## 8. Wrap-up

- Metrics: p99 read/write per consistency level, hinted-handoff backlog, repair progress, compaction backlog, tombstone counts, gossip convergence, per-node load (hot partitions).
- Operations: rolling upgrades (no leader → easy), rack/AZ-aware placement, backups via SSTable snapshots.
- Hot partition: one key with huge traffic → split by salting at the app layer; the store can't fix it.
- The honest limits: no cross-key transactions, eventual consistency by default, LWW can lose writes with clock skew (use NTP + hybrid logical clocks).

## Deep-dive ladders (Bad → Good → Great)

**Replication & consistency**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Primary/replica with async replication, reads anywhere | stale reads, failover loses writes, leader bottleneck |
| 🟨 Good | Leaderless N/W/R quorums with LWW | tunable, always-writable, no failover |
| 🟩 Great | + version vectors or hybrid clocks, read repair, Merkle anti-entropy, hinted handoff, tombstone GC, rack-aware placement | converges and survives real failures |

## Common follow-ups

- *CP instead?* Raft group per partition (leader per range); writes go to the leader; majority commit; strongly consistent reads from leader; higher latency, needs leader election → CockroachDB/TiKV/Spanner model.
- *How do you add a secondary index?* Local per-node index (scatter-gather reads) vs global index as a separate table maintained async — tradeoffs.
- *Why a client library vs a proxy?* Fewer hops; but proxies simplify polyglot clients.
- *Paper to cite:* Dynamo (DeCandia et al., 2007); Bigtable for the LSM/tablet model.

## Level expectations

| Mid-level (L4) | Senior (L5) | Staff (L6) |
|---|---|---|
| Consistent hashing + replication + simple get/put | Quorums with W+R>N, versioning choice, read repair/anti-entropy/hinted handoff, gossip + failure detection, LSM engine | CP alternative (Raft per range), secondary index strategies, hot partitions, operational concerns (repair, compaction, upgrades), Dynamo/Bigtable citations |
