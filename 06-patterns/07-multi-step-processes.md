# Pattern 7 — Multi-step Processes (workflows)

**Recognize it:** one business operation = several steps across services, some of which can fail or take time, and the whole thing must end in a consistent state: place order (reserve inventory → charge → ship → notify), user onboarding (create account → KYC → provision → email), refund, subscription renewal, a CI pipeline, an ML training job.

## The ladder

```mermaid
flowchart LR
    A["Bad: sequential calls in one<br/>request handler; crash mid-way<br/>= half-done, nobody knows"] --> B["Good: durable state machine<br/>status column + idempotent steps<br/>+ retry worker"]
    B --> C["Good: event-driven choreography<br/>(services react to events)"]
    C --> D["Great: orchestrated saga /<br/>workflow engine (Temporal,<br/>Step Functions) with compensation<br/>and audit trail"]
```

| Rung | How | Pick when | Watch out |
|---|---|---|---|
| **Single-service state machine** | a `status` column (`CREATED → PAID → SHIPPED`), each transition a conditional update, a worker that advances/retries | few steps, one team, one DB | you're writing your own retry/timeout logic; fine at small scope |
| **Choreography (events)** | each service emits events; others subscribe; no central brain | loosely coupled teams, simple linear flows | hard to see the whole flow; cycles; compensation logic scattered |
| **Orchestration (saga coordinator)** | a coordinator drives steps, records progress durably, runs compensations on failure | most interview answers: explicit, visible, testable | coordinator must be HA with durable state (it is a workflow engine) |
| **Workflow engine** | Temporal/Cadence, AWS Step Functions, Conductor: code or DSL defines the workflow; the engine persists each step, retries, timers, signals | long-lived (hours–days), many steps, human approval steps, strong audit needs | operational cost; learning curve |

## The reference saga

```mermaid
flowchart LR
    O[Order service\nstatus=PENDING] --> P[Payment: authorize\nidempotency key]
    P --> I[Inventory: reserve]
    I --> S[Shipping: create]
    S --> D[Order CONFIRMED\nnotify]
    I -. fail .-> Pc[Compensate:\nvoid payment]
    S -. fail .-> Ic[Compensate:\nrelease inventory] --> Pc
    Pc --> F[Order FAILED\nnotify]
```

## Non-negotiables (say all four)

1. **Durable progress**: every step's outcome is written before moving on (DB row or engine history). A crash resumes from the last recorded step.
2. **Idempotent steps**: each step can run twice safely (idempotency keys to payment providers; conditional updates; deterministic outputs).
3. **Compensation, not rollback**: you can't un-send an email; you can refund a charge. Compensations are also idempotent and may themselves retry.
4. **Timeouts & stuck detection**: a step that never returns is a failure after T; sweeper finds workflows stuck > X minutes.

## The outbox, again

"Write the order and publish the event" is two systems → use the transactional outbox (event row in the same DB transaction; CDC/relay publishes). It's the glue for every rung above.

## The probes

- *Payment succeeded but your service crashed before recording it?* → idempotency key on the provider call; on retry the provider returns the same result; or query the provider by key during recovery; reconciliation job daily.
- *Inventory reserved, payment failed?* → compensate: release inventory; order → FAILED; user notified.
- *How do you see where an order is stuck?* → the workflow state is queryable (status + step + last error); dashboards on stuck counts by step.
- *Why not 2PC across services?* → blocking, coupling, no cloud service supports it; sagas trade isolation for availability — and expose intermediate states on purpose.
- *Long human step (approval)?* → workflow waits on a signal with a timeout (Temporal shines here).

## Used in

[Ticketmaster confirm/pay](../03-case-studies/08-ticketmaster.md) · [Payment system](../03-case-studies/18-payment-system.md) · [Job scheduler](../03-case-studies/17-job-scheduler.md) · [YouTube transcoding DAG](../03-case-studies/05-youtube.md) · fundamentals: [distributed transactions](../01-fundamentals/15-distributed-transactions.md), [message queues](../01-fundamentals/08-message-queues.md)
