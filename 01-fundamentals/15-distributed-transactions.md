# Distributed Transactions: 2PC, Sagas, Outbox, Locks

**One line:** once data is split across services or shards, "all or nothing" is expensive. Prefer designs that *avoid* needing it (co-locate, idempotency, eventual consistency with compensation); when you can't, know 2PC and sagas.

## First, try not to need it

- Put the data that must change together on **one shard / one DB** (choose the shard key accordingly).
- Make operations **idempotent** and **retry** instead of coordinating.
- Accept **eventual consistency** with a **compensating action** when something fails later.

## Two-phase commit (2PC)

```mermaid
sequenceDiagram
    participant Co as Coordinator
    participant A as Participant A
    participant B as Participant B
    Note over Co,B: Phase 1 — prepare
    Co->>A: PREPARE
    Co->>B: PREPARE
    A-->>Co: YES (locked, written to log)
    B-->>Co: YES
    Note over Co,B: Phase 2 — commit
    Co->>A: COMMIT
    Co->>B: COMMIT
```

- Atomic across participants. Used inside databases (Spanner, CockroachDB across ranges; XA in Java-land).
- Problems: **blocking** — if the coordinator dies between phases, participants hold locks indefinitely; latency of two round trips; coordinator is a SPOF. Rarely what you want across *microservices*.

## Saga — the microservices answer

A sequence of local transactions, each publishing an event; on failure, run **compensating transactions** in reverse.

```mermaid
flowchart LR
    O[Create order\nPENDING] --> P[Reserve payment]
    P --> I[Reserve inventory]
    I --> S[Schedule shipping]
    S --> D[Order CONFIRMED]
    I -. fail .-> Pc[Refund payment]
    S -. fail .-> Ic[Release inventory] --> Pc
    Pc --> F[Order FAILED]
```

- **Choreography**: services react to each other's events (simple, hard to trace). **Orchestration**: a saga coordinator (Temporal, Step Functions, a state machine in a DB) drives steps (explicit, easier to reason about — prefer this in interviews).
- Not isolated: another request can see the intermediate state ("PENDING"). Design statuses to be visible and meaningful.
- Each step must be idempotent (retries) and compensations must be idempotent too.

## Transactional outbox (recap)

Write business row + event row in one local transaction; a relay/CDC publishes. Removes the "DB committed but event lost" dual-write problem. See [message queues](08-message-queues.md).

## Distributed locks

- Use for: leader election, "only one worker processes this job", mutual exclusion over a resource.
- Implement with a **lease** in a consensus store (etcd/ZooKeeper/Consul) or Redis `SET NX PX` (fine for best-effort; Redlock is debated — say you'd use etcd for correctness-critical).
- Always with **TTL** (holder may die) and a **fencing token** (monotonic number; storage rejects writes with an older token) so a paused-then-resumed holder can't clobber the new one.

```mermaid
sequenceDiagram
    participant W1 as Worker 1
    participant L as Lock service
    participant S as Storage
    participant W2 as Worker 2
    W1->>L: acquire → token 33
    Note over W1: GC pause… lease expires
    W2->>L: acquire → token 34
    W2->>S: write (token 34) ✓
    W1->>S: write (token 33) ✗ rejected (stale)
```

## Optimistic concurrency (often all you need)

`UPDATE seats SET status='booked', version=version+1 WHERE id=? AND version=?` → 0 rows affected means someone else won. No locks held across network calls. Great for inventory, seat booking, document edits.

## Exactly-once effects, realistically

at-least-once delivery + idempotent consumer (dedupe table keyed by event ID, or conditional writes) = effectively-once. Say this phrase.

## In the interview, say

- "Order placement is a saga orchestrated by an order service: reserve payment → reserve inventory → confirm; failures trigger compensations (refund, release)."
- "I avoid 2PC across services — it blocks on coordinator failure. Within one DB/shard I just use a transaction."
- "Seat booking is a conditional update with a version column; the loser gets a 409."
- "The job scheduler takes a lease in etcd with a fencing token so a zombie worker can't double-process."
