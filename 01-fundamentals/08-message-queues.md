# Message Queues & Event Streaming

**One line:** decouple producers from consumers in time and throughput. A queue absorbs bursts, lets slow work happen asynchronously, retries failures, and fans one event out to many consumers.

```mermaid
flowchart LR
    P1[API server] & P2[API server] -->|publish| T[[Topic / queue]]
    T --> C1[Consumer group A\nfan-out workers]
    T --> C2[Consumer group B\nsearch indexer]
    T --> C3[Consumer group C\nanalytics]
    C1 -.->|fail → retry| T
    C1 -.->|fail N times| DLQ[[Dead-letter queue]]
```

## When to introduce a queue (say the reason)

| Reason | Example |
|---|---|
| **Buffer bursts** | 100k orders/s during a flash sale; DB handles 5k/s → queue absorbs, workers drain |
| **Async work** | Send email, generate thumbnail, transcode video — user shouldn't wait |
| **Fan-out** | One "post created" event → feed service, search, notifications, analytics |
| **Decoupling / resilience** | If the notification service is down, posts still succeed; events wait |
| **Ordering** | Per-key ordered processing (per user, per chat) via partitions |
| **Replay** | Rebuild a search index from the event log |

## Queue vs log (the distinction that matters)

| | Message queue (RabbitMQ, SQS) | Distributed log (Kafka, Pulsar, Kinesis) |
|---|---|---|
| Model | Message delivered to one consumer, then deleted | Append-only log, partitioned; consumers track their own offset; retained for days |
| Fan-out | Needs exchanges/topics per consumer | Free: each consumer group reads independently |
| Replay | No | Yes (rewind offset) |
| Ordering | Per queue (roughly) | **Strict per partition** |
| Throughput | 10s of k/s | millions/s |
| Use | Task queues, RPC-ish work | Event streaming, CDC, audit log, analytics pipelines |

## Kafka mental model

- **Topic** → N **partitions** (unit of parallelism & ordering). Key → partition via hash, so all events for `user:42` are ordered.
- **Consumer group**: each partition is read by exactly one consumer in the group → max parallelism = #partitions.
- **Offsets** committed by consumer; crash → resume from last commit → **at-least-once** by default.
- Retention by time/size; compaction keeps the latest per key.
- Brokers replicate partitions (leader + ISR followers); `acks=all` for durability.

## Delivery semantics (be precise)

| Semantics | How | Consequence |
|---|---|---|
| At-most-once | Ack before processing | Can lose messages. Metrics, logs |
| **At-least-once** (default) | Ack after processing; redeliver on failure | **Duplicates** → consumers must be idempotent |
| Exactly-once | Idempotent producer + transactional offsets (Kafka), or at-least-once + **idempotent consumer** (dedupe by message ID) | Realistic "exactly-once" = at-least-once + idempotency. Say this. |

## Patterns you must know

### Transactional outbox
Problem: "write to DB, then publish event" — crash in between loses the event (or publishes without the write).
Fix: write the event to an `outbox` table **in the same DB transaction**; a relay (or CDC like Debezium) publishes from the outbox. Atomic.

```mermaid
sequenceDiagram
    participant S as Service
    participant DB as DB
    participant R as Relay / CDC
    participant K as Kafka
    S->>DB: BEGIN, INSERT order, INSERT outbox(event), COMMIT (one txn)
    R->>DB: poll / tail WAL
    R->>K: publish event
    R->>DB: mark outbox row sent
```

### Dead-letter queue (DLQ)
After N failed attempts, park the message for inspection instead of blocking the partition forever (poison pill).

### Backpressure
Monitor **consumer lag** (offset delta). Lag rising = add consumers (up to #partitions), or increase partitions, or shed load. Lag is the #1 metric for any async system — say it.

### Priority / delay
Separate topics per priority; delayed delivery via scheduled queues (SQS delay, Redis sorted set by fire-time, or a "timer wheel" service).

## Ordering across the system

Kafka orders only within a partition. If you need "user's events in order", key by user. If you need "global order", you don't scale — rethink. Reordering consumers can handle: use version numbers / timestamps and make applies idempotent & monotonic.

## In the interview, say

- "Post creation writes to the DB and an outbox row in one transaction; CDC publishes to Kafka; fan-out, search, and notifications each consume as separate groups."
- "Kafka keyed by `user_id` → per-user ordering; 64 partitions → up to 64 consumers per group."
- "At-least-once delivery, so every consumer is idempotent — I dedupe on event ID."
- "I'll alert on consumer lag > 30 s; failed messages go to a DLQ after 5 retries."
- "RabbitMQ/SQS would be fine for a plain task queue, but I want replay and multi-consumer fan-out, so Kafka."
