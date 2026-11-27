# Consistency, CAP, and PACELC

**One line:** in a distributed system, when the network breaks (and it will), you must choose between refusing some requests (consistency) or answering with possibly stale data (availability). Even without partitions, you trade latency for consistency.

## CAP in 30 seconds

```mermaid
flowchart TB
    P[Network partition happens\nnode A can't reach node B] --> Q{What does B do\nwith a request?}
    Q -->|Refuse or block\nuntil it can confirm with A| CP[CP: consistent,\nnot available]
    Q -->|Answer with what it has| AP[AP: available,\npossibly stale]
```

- **C** = linearizability (every read sees the latest write, as if there were one copy). **A** = every non-failed node answers. **P** = partitions happen. You can't drop P, so it's really **C vs A *during* a partition**.
- Don't say "we'll pick CA." That's a single-node system.
- CAP is per-operation, not per-system: a system can be CP for payments and AP for the feed.

## PACELC — the better model

> if **P**artition: **A**vailability vs **C**onsistency; **E**lse: **L**atency vs **C**onsistency.

Even with no partition, strong consistency costs latency (a quorum/consensus round trip, cross-region ~100 ms). Saying "PACELC" and explaining the E-L-C half is a senior signal.

| System | P: A or C | E: L or C |
|---|---|---|
| Cassandra, DynamoDB (default) | A | L |
| MongoDB, HBase | C | C |
| Spanner, CockroachDB | C | C (pays latency for true-time / consensus) |
| Postgres single-leader w/ async replicas | reads from replicas: A/L; reads from leader: C |

## The consistency ladder (weakest → strongest)

| Model | Guarantee | Cost | Typical use |
|---|---|---|---|
| **Eventual** | If writes stop, replicas converge | cheapest | DNS, feeds, counters, caches |
| **Read-your-writes** | You see your own writes | route the writer's reads to the leader | profile edits |
| **Monotonic reads** | Never go back in time | sticky replica per client | timelines |
| **Causal** | Causes before effects | version vectors / causal tokens | comments & replies, chat |
| **Sequential / serializable** | All ops appear in some global order | consensus or single leader | most DB transactions |
| **Linearizable** | Global order *and* real-time: once a write returns, everyone sees it | consensus per op; cross-region latency | leader election, locks, unique username, inventory counters |

Pick the **weakest model that doesn't break the product**. Interviewers want to hear that you know most of the system can be eventually consistent and *exactly which parts* can't.

## Where you actually need strong consistency

- Money (balances, double-charging)
- Inventory / seats / unique handles (double-booking)
- Locks, leader election, config
- Anything where "two people both succeeded" is a bug

Where you don't: feeds, likes counts, view counts, search indexes, analytics, notifications, recommendations.

## Consensus (one paragraph you should be able to say)

To get linearizability with fault tolerance you need **consensus** (Paxos / Raft / Zab). Raft: nodes elect a leader with a majority; the leader appends to a replicated log; an entry is committed once a majority has it; a new leader is elected if heartbeats stop. Needs a **majority** (3 of 5) → tolerates ⌊(N−1)/2⌋ failures. Used in etcd, ZooKeeper, Consul, CockroachDB (per range), Spanner (Paxos per split), Kafka (KRaft). You rarely build consensus in an interview; you *use* it: "leader election via etcd/ZooKeeper lease."

## Idioms that avoid needing strong consistency

- **Idempotent operations** + retries instead of exactly-once delivery.
- **Conditional writes** (compare-and-set, `UPDATE ... WHERE version = ?`) — optimistic concurrency without distributed locks.
- **Append-only logs** + replay (event sourcing) → conflicts become merges.
- **Reservation with expiry** (hold a seat for 10 min) instead of a long transaction.
- **CRDTs** for counters/sets that merge automatically (Riak, collaborative apps).

## In the interview, say

- "The feed is AP/eventually consistent — stale by a few seconds is fine. Booking a seat is CP — I'll use a single-leader DB with a transaction (or a conditional write)."
- "PACELC: even without partitions I don't want to pay cross-region consensus latency on every read, so reads come from the local replica."
- "I need linearizability only for [username uniqueness]; I'll route that to a strongly consistent store rather than make the whole system CP."
- "Leader election via a lease in etcd — Raft underneath, I don't need to build it."
