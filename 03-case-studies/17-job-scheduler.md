# Case Study 17 — Distributed Job Scheduler (cron-as-a-service / Airflow-lite)

**Why it's asked:** an infrastructure classic (Google, Amazon, Stripe): "run this job at 9:00 daily / in 2 hours / every 5 minutes, exactly once, even if machines die". Tests leases, fencing, exactly-once semantics, timing wheels, and the difference between *scheduling* and *executing*.

**Difficulty:** ★★★ · **Level:** L5–L6 · **Time:** 45 min

**Patterns:** [long-running tasks](../06-patterns/02-long-running-tasks.md) · [contention](../06-patterns/03-contention.md) · [multi-step](../06-patterns/07-multi-step-processes.md)

---

## 1. Requirements

**Functional**
- Create a job with a schedule: one-shot at time T, or recurring (cron expression). Payload = what to run (HTTP callback / container / function) + params.
- Run jobs on time; record each run's status, logs/result; retries with policy; cancel/pause; list runs.
- Optional: dependencies (DAGs), priorities, per-tenant quotas.

**Non-functional**
- **At-least-once execution with effectively-once semantics** (no job silently skipped; duplicates prevented or made harmless).
- Timeliness: start within a few seconds of the scheduled time (p99 < 10 s).
- Scale: 10M jobs, 10k executions/s at peak minutes (everything scheduled on the hour).
- Highly available; survive scheduler/worker crashes without losing or duplicating runs.

**Hard parts:** picking due jobs efficiently at scale; making sure *exactly one* scheduler fires a job; executing exactly once-ish despite worker death; the top-of-the-hour thundering herd.

## 2. API

```
POST /v1/jobs      {name, schedule: {cron|at}, action: {type, url|image, params}, retry: {max, backoff}, timeout, priority, idempotency_key}
GET  /v1/jobs/{id} ; PATCH (pause/resume) ; DELETE
GET  /v1/jobs/{id}/runs?cursor=     → [{run_id, scheduled_for, started_at, status, attempt, result_url}]
POST /v1/runs/{id}/cancel
```

## 3. Data model

```
jobs(id, owner_id, schedule, action, retry_policy, timeout, priority, status[ACTIVE|PAUSED], next_run_at, version)
   index (next_run_at) WHERE status='ACTIVE'      -- the hot query: "what's due?"
runs(id, job_id, scheduled_for, attempt, status[SCHEDULED|QUEUED|RUNNING|SUCCEEDED|FAILED|CANCELLED], worker_id, lease_until, started_at, finished_at, result_url)
   unique (job_id, scheduled_for, attempt)          -- dedupe: one row per logical execution
```
Postgres is fine up to millions of jobs: the due query is an index range scan. Shard by `job_id` (hash) when needed; each shard runs its own scheduler.

## 4. High-level design

```mermaid
flowchart LR
    U[Clients] --> API[Job API] --> DB[(Jobs + Runs DB)]
    SCH[Scheduler\nleader per shard\npolls due jobs every 1s] -->|SELECT due … FOR UPDATE SKIP LOCKED| DB
    SCH -->|create run row,\nadvance next_run_at| DB
    SCH -->|enqueue run_id| Q[[Queue\nper priority]]
    Q --> W[Workers\nclaim lease, execute, heartbeat]
    W -->|status, result| DB
    W --> T[Target: HTTP / container]
    ETCD[(etcd: leader election\nper shard)] -.-> SCH
    W -.->|fail N× | DLQ[[DLQ / alert]]
```

Separate **scheduling** (deciding a run is due → durable run row → queue) from **execution** (workers pull, run, report). Both are idempotent at their boundary.

## 5. Deep dive A — finding due jobs without a thundering herd

- **Polling the index** (`WHERE next_run_at <= now() AND status='ACTIVE' ORDER BY next_run_at LIMIT 1000 FOR UPDATE SKIP LOCKED`) every ~1 s is simple, scales to ~10k due/s per shard with Postgres, and `SKIP LOCKED` lets multiple scheduler instances work the same shard safely. Say this first — it's the pragmatic answer.
- **Timing wheel / ZSET** alternative: Redis `ZADD due_jobs <ts> job_id`, scheduler does `ZRANGEBYSCORE 0 now LIMIT 1000` — faster, but Redis isn't durable; use it as an *index* over the DB (rebuildable), not the truth.
- For each due job in one transaction: insert `runs(job_id, scheduled_for)` (unique constraint = idempotent), compute `next_run_at` from the cron, update the job. If the scheduler crashes mid-way, the transaction rolled back → next tick retries.
- **Top of the hour**: 1M jobs due at 09:00:00. Options: (a) jitter — allow `jitter_seconds` per job and spread; (b) the scheduler creates run rows in batches and enqueues; workers drain at their rate — jobs start a bit late, which is what "timeliness p99 < 10 s" budget is for; (c) pre-materialize the next hour's runs ahead of time so 09:00 is just "enqueue", not "compute".

## 6. Deep dive B — exactly one scheduler acts (leases & fencing)

- One scheduler leader per shard elected via etcd/ZooKeeper lease (or simply rely on `SKIP LOCKED` with multiple active schedulers — simpler, and the DB serializes). Choose one and say why: `SKIP LOCKED` needs no leader; a leader is useful when using a Redis timing wheel.
- If a scheduler pauses (GC) past its lease and a new leader starts, the old one may still try to enqueue: the **unique `(job_id, scheduled_for)`** constraint makes the duplicate insert fail → no double run. That constraint is the real safety net, not the lease.
- Missed window (scheduler down 10 min): on recovery, due jobs are simply still due → they run late; policy per job: `catch_up: run_all | run_latest | skip`.

## 7. Deep dive C — executing effectively once

- Worker **claims** a run: `UPDATE runs SET status='RUNNING', worker_id=?, lease_until=now()+60s WHERE id=? AND status='QUEUED'` → 1 row = mine. Heartbeat extends `lease_until` every 20 s.
- Worker dies → a **reaper** finds `RUNNING AND lease_until < now()` → marks `FAILED(attempt n)` → if retries remain, inserts a new attempt row and re-enqueues (backoff).
- The target can still be invoked twice (worker ran it, then died before reporting). So: pass `run_id` (and attempt) to the target as an **idempotency key**; the contract is "targets must be idempotent". Say this explicitly — exactly-once execution is impossible to guarantee from the scheduler alone.
- Timeouts: the worker enforces `job.timeout`; long jobs heartbeat.
- Retries: exponential backoff with jitter; max attempts → terminal FAILED + alert/DLQ.

## 8. Scaling, priorities, isolation

- Shard jobs by `hash(job_id)` across N DB shards; each shard has its own scheduler(s) and queue; add shards for more throughput.
- Queues per priority (`critical`, `default`, `batch`); per-tenant token buckets so one tenant's 100k jobs don't starve others.
- Workers autoscale on queue depth; pools per action type (HTTP callbacks are cheap; container jobs need compute).
- DAGs (if asked): a run becomes `QUEUED` only when all upstream runs for the same logical date `SUCCEEDED`; store edges; the scheduler evaluates readiness on each completion event (Airflow model).

## 9. Wrap-up

- Metrics: schedule lag (scheduled_for → started_at p99), queue depth, running count, failure rate by job, reaper reclaims (worker deaths), scheduler tick duration.
- Degradation: queue down → scheduler keeps creating run rows (durable) and enqueues when back; DB down → nothing runs (by design — it's the truth); say RPO=0, RTO=failover time.
- Observability for users: run history, logs link, "why didn't my job run" is answered by the runs table.

## Common follow-ups

- *Why not cron on one box?* → SPOF, no history, no retries, no scale; this design *is* distributed cron.
- *Clock skew?* → schedulers use DB time (`now()`), not local clocks; one-second tolerance.
- *Millions of one-shot "send reminder at T" items?* → same table; or a Redis ZSET timing wheel per shard with DB as truth; or Kafka delayed topics.
- *Exactly-once?* → at-least-once + unique run rows + idempotent targets = effectively once.

## Level expectations

| Mid-level | Senior | Staff |
|---|---|---|
| Jobs table + poller + queue + workers; retries | Separates scheduling from execution; `SKIP LOCKED`/leases; unique run rows as the dedupe; lease + reaper; idempotent targets; the 09:00 herd | Catch-up policies, sharding the scheduler, DAG readiness evaluation, tenant isolation, cost of pre-materialization vs on-demand, how Airflow/Temporal/Quartz differ |
