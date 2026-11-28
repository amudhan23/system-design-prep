# Pattern 2 — Managing Long-Running Tasks

**Recognize it:** the user triggers work that takes longer than a request should (video transcoding, PDF/report generation, bulk import/export, sending 1M emails, running a model, web crawl). The user needs an immediate acknowledgment and a way to learn the outcome.

## The ladder

```mermaid
flowchart LR
    A["Bad: do it in the request<br/>(timeouts, retries re-run work,<br/>server dies = work lost)"] --> B["Good: queue + workers<br/>202 Accepted + job_id,<br/>client polls status"]
    B --> C["Great: + retries w/ backoff,<br/>idempotent steps, DLQ,<br/>priority lanes, progress events,<br/>push completion (SSE/webhook)"]
```

| Rung | Pick when |
|---|---|
| **Synchronous** | work is < ~500 ms and failure is fine to surface immediately. Honest senior answer: "a thumbnail for a 200 KB image can be sync; don't add a queue for that." |
| **Queue + worker pool** | anything > 1 s, bursty, or where the caller must not wait. `POST /jobs → 202 {job_id}`; `GET /jobs/{id}` returns `QUEUED/RUNNING/DONE/FAILED` + result pointer |
| **Hardened pipeline** | money/durability matters or volume is large: retries, idempotency, DLQ, per-tenant fairness, priority, checkpointing for very long jobs, observability on lag |

## The reference architecture

```mermaid
flowchart LR
    C[Client] -->|POST /jobs| API[API]
    API -->|insert job QUEUED| DB[(Jobs table)]
    API -->|enqueue job_id| Q[[Queue: SQS / Kafka / Redis]]
    API -->|202 job_id| C
    Q --> W[Worker pool\nautoscale on queue depth]
    W -->|claim: UPDATE jobs SET status=RUNNING WHERE id=? AND status=QUEUED| DB
    W -->|do work, write output| S[(Blob / result store)]
    W -->|DONE + result_url| DB
    W -.->|fail N× | DLQ[[Dead-letter queue]]
    C -->|GET /jobs/id  or SSE / webhook| API
```

## Decisions to make out loud

| Decision | Options | Default |
|---|---|---|
| Queue | SQS/RabbitMQ (task queue, visibility timeout) · Kafka (ordered, replayable, partitioned) · Redis lists/streams (cheap, fast, less durable) · DB table as a queue (`SELECT … FOR UPDATE SKIP LOCKED`) | SQS-like for plain jobs; Kafka when you need ordering/replay/high volume; a DB queue is *fine* at < ~1k jobs/s and keeps one less system |
| Status | DB row per job (source of truth) | always; the queue is transport, not state |
| Completion notice | client polls (simple) · SSE/WebSocket push · webhook (server-to-server) · email | polling with backoff unless latency matters |
| Idempotency | job has a client-supplied key; each step writes deterministic output paths; "claim" is a conditional update | always — queues deliver at-least-once |
| Retries | exponential backoff + jitter; max attempts; then DLQ with alert | always |
| Big jobs | split into sub-tasks (chunks) with a parent that tracks completion (fan-out/fan-in), checkpoints for resumability | video transcoding, crawls, batch exports |
| Priority / fairness | separate queues per priority; per-tenant token bucket so one customer's 1M-row import doesn't starve others | multi-tenant systems |
| Worker death mid-job | visibility timeout (SQS) / lease with heartbeat → job returns to queue; since steps are idempotent, redo is safe | mention explicitly — it's the classic probe |

## Failure modes to name

- Queue backs up → monitor **lag/age of oldest message**; autoscale workers; shed low priority.
- Poison message crashes workers in a loop → max attempts + DLQ.
- Duplicate processing → idempotency key + conditional claim.
- Job "stuck RUNNING" forever → lease/heartbeat + a sweeper that requeues stale leases.
- Results too large for the DB → blob storage, DB stores a pointer + checksum.

## Used in

[YouTube transcoding](../03-case-studies/05-youtube.md) · [Notifications](../03-case-studies/10-notification-system.md) · [Web crawler](../03-case-studies/11-web-crawler.md) · [Job scheduler](../03-case-studies/17-job-scheduler.md) · [Payment system](../03-case-studies/18-payment-system.md) · fundamentals: [message queues](../01-fundamentals/08-message-queues.md)
