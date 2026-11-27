# Database Replication

**One line:** keep copies of the same data on multiple machines for **availability** (survive a node dying), **read scaling** (serve reads from replicas), and **latency** (put a copy near users).

## Single-leader (primary/replica) — the default

```mermaid
flowchart LR
    W[Writes] --> L[(Leader)]
    L -->|replication log\nsync or async| F1[(Follower 1)]
    L -->|replication log| F2[(Follower 2)]
    R1[Reads] --> F1
    R2[Reads] --> F2
    R0[Reads needing\nfreshness] --> L
```

- All writes go to the leader; it streams a log (WAL / binlog) to followers.
- **Async replication** (default): leader acks before followers have it. Fast; if leader dies, last few ms of writes can be lost; followers lag.
- **Sync replication**: leader waits for ≥1 follower. No loss on failover; slower; one slow follower stalls writes. Usually "semi-sync": one sync follower, rest async.
- **Failover:** detect leader death (heartbeat timeout), promote the most up-to-date follower, repoint clients. Dangers: split brain (two leaders), lost writes, choosing timeout too short (flapping) or too long (long outage).

### Replication lag problems (interviewers love these)

| Problem | Example | Fix |
|---|---|---|
| **Read-your-own-writes** | User updates profile, refreshes, sees old profile | Read from leader for a short window after the user writes (or for data the user just modified); or route by last-write timestamp |
| **Monotonic reads** | Refresh shows a comment, refresh again it's gone (hit a more-lagged replica) | Pin a user to one replica (hash by user_id) |
| **Consistent prefix** | See an answer before its question | Causally related writes go to the same partition |

## Multi-leader

Multiple nodes accept writes (typically one per region), replicate to each other asynchronously.
- Pro: low write latency per region; survives a region outage.
- Con: **write conflicts** — same row changed in two regions. Must resolve: last-write-wins (loses data), merge functions, CRDTs, or app-level resolution.
- Use for: multi-region with mostly region-local data; offline-first/collaborative apps (each device is a "leader").

## Leaderless (Dynamo-style: Cassandra, Riak, DynamoDB's original)

```mermaid
flowchart LR
    C[Client / coordinator] -->|write to N=3| A[(Node A)] & B[(Node B)] & D[(Node C)]
    C -.->|ack after W=2| C
```

- Write to N replicas, succeed after **W** acks; read from **R** replicas, take newest. If **W + R > N**, reads see latest write (quorum).
- No failover needed (no leader!). Great availability and write throughput.
- Stale replicas fixed by **read repair** (on read, update stale replicas) and **anti-entropy** (background Merkle-tree sync). **Hinted handoff** holds writes for a down node.
- Conflicts resolved with version vectors / LWW. Cassandra uses LWW by timestamp (so clock skew matters).
- Tunable: W=1,R=1 → fastest, weakest. W=N → strong-ish writes. Typical: N=3, W=2, R=2.

## Which to choose

| Need | Pick |
|---|---|
| Default OLTP, transactions, relational | Single-leader (Postgres/MySQL + replicas) |
| Very high write throughput, always-on, simple access by key | Leaderless (Cassandra/Scylla) or managed (DynamoDB) |
| Multi-region active-active with region-local data | Multi-leader (or a globally-distributed DB like Spanner/CockroachDB that does consensus per shard) |

## In the interview, say

- "Postgres with one leader and two async replicas; reads go to replicas, writes to the leader. For read-your-writes I'll read from the leader for 5 s after a user writes."
- "Failover is automatic via [Patroni / managed RDS] — I'll call out the split-brain risk and use fencing."
- "For the message store I'd use Cassandra: leaderless, N=3, W=2, R=2 — quorum reads give me enough consistency and writes scale linearly."
- "Replication gives availability; it does **not** give me more write capacity. For that I need [sharding](05-database-sharding.md)."
