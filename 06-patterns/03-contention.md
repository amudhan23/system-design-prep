# Pattern 3 — Dealing with Contention

**Recognize it:** many actors want the same scarce resource at the same time and *exactly one* may win: the last ticket, the last unit of stock, a username, a seat, an auction bid, a driver assignment, a coupon with 1,000 uses, "only one worker runs this job".

The test is whether you can get correctness **without** reaching for a distributed lock first.

## The ladder

```mermaid
flowchart LR
    A["Bad: read-check-write<br/>in app code (race)"] --> B["Good: single-DB atomicity<br/>transaction + row lock, or<br/>conditional UPDATE (optimistic)"]
    B --> C["Good: distributed lock / lease<br/>(Redis SET NX, ZooKeeper)<br/>when the resource spans systems"]
    C --> D["Great: serialize via a queue<br/>(one partition per resource)<br/>or consensus (Raft) for<br/>correctness-critical state"]
```

| Rung | How | Pick when | Watch out |
|---|---|---|---|
| **Pessimistic lock** | `SELECT … FOR UPDATE` then update in the same transaction | high contention on a few rows, short critical section, single DB | lock waits & deadlocks (order the keys), long transactions hold locks |
| **Optimistic (conditional write)** | `UPDATE … SET status='HELD', version=version+1 WHERE id=? AND status='AVAILABLE'` → affected rows 1 = won | the usual winner: low-to-medium contention, no locks held across network calls, works in DynamoDB/Cassandra LWT too | retry loops under *very* high contention (then pre-filter with a cache/queue) |
| **Distributed lock / lease** | `SET lock:res me NX PX 10000` (Redis) or an etcd/ZooKeeper lease; **always with TTL + fencing token** | the critical section spans multiple systems (e.g. call a payment API then write) or elects a single worker | lock expiry while holder is paused → fencing token so stale holders are rejected; Redis single-node lock is best-effort |
| **Queue serialization** | all operations on resource X go to one Kafka partition / one single-threaded worker (matching engines, auction bids) | you need total order + high throughput per resource, and async result is acceptable | the partition is a throughput ceiling per resource; results come back async |
| **Consensus / strongly consistent store** | Spanner/CockroachDB/etcd transactions | correctness across regions/shards with no single DB | latency (cross-region round trips), complexity |

## Reduce contention before coordinating

- **Pre-filter the losers cheaply**: a Redis `DECR` or a lock-lease in front of the DB sheds 99% of requests for a sold-out item before they touch Postgres. Redis is not the truth; the DB is.
- **Reservation with expiry**: hold for 10 min (`hold_expires_at`), confirm later. Converts a long transaction into two short conditional updates.
- **Shard the counter**: 1,000-use coupon → 10 sub-counters of 100; most requests hit a random one; aggregate on read.
- **Admission control**: a virtual waiting room turns 1M simultaneous buyers into a 500/s stream ([Ticketmaster](../03-case-studies/08-ticketmaster.md)).
- **Design keys so the contended rows live on one shard** → single-shard transaction instead of 2PC.

## The probes

- *Two API servers read "1 left" simultaneously — what happens?* → with the conditional update, exactly one `UPDATE` matches; the other gets 0 rows → 409.
- *What if the lock holder dies / pauses for a GC?* → TTL releases it; fencing token prevents the zombie's late write.
- *Why not 2PC?* → blocking on coordinator failure; avoid across services; fine inside one DB.
- *Can Redis be the source of truth?* → not for money/inventory: it can lose the last writes on failover; use it to shed load and reconcile with the DB.

## Used in

[Ticketmaster](../03-case-studies/08-ticketmaster.md) · [Uber matching](../03-case-studies/06-uber.md) · [Job scheduler](../03-case-studies/17-job-scheduler.md) · [Payment system](../03-case-studies/18-payment-system.md) · [Online auction sketch](../03-case-studies/21-quick-sketches.md) · fundamentals: [distributed transactions](../01-fundamentals/15-distributed-transactions.md)
