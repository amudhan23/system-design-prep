# Observability, Resilience & Graceful Degradation

**One line:** ~20% of a senior score is "operational maturity": can you tell when it's broken, keep it mostly working when a dependency fails, and ship changes safely? Spend 2 minutes on this in every interview, unprompted.

## Observability — the three pillars, in one picture

```mermaid
flowchart LR
    S[Services] -->|metrics: counters, gauges, histograms| M[(Prometheus / Datadog)]
    S -->|structured logs w/ trace_id| L[(Loki / ELK / Splunk)]
    S -->|spans| T[(Jaeger / Tempo / Honeycomb)]
    M --> A[Alerts → on-call]
    M & L & T --> D[Dashboards]
```

**Metrics to name per component** (the "golden signals"): **latency** (p50/p95/p99), **traffic** (QPS), **errors** (rate by class), **saturation** (CPU, memory, queue depth, connection pool). Plus system-specific: cache hit rate, replication lag, consumer lag, DLQ size, WebSocket connection count.

**Alert on symptoms, not causes**: "p99 feed latency > 500 ms for 5 min" and "error rate > 1%", not "CPU > 80%". Tie alerts to **SLOs** (e.g. 99.9% availability/month = 43 min error budget).

**Tracing**: propagate a `trace_id` through every hop and queue message; that's how you debug "why is this request slow" across 8 services.

## Resilience patterns

| Pattern | What | Say when |
|---|---|---|
| **Timeouts** | Every call has one; budget across hops | always |
| **Retries w/ backoff + jitter** | Only on idempotent ops; cap attempts | any network call |
| **Circuit breaker** | After N failures, fail fast for T seconds, then probe | calling a flaky dependency |
| **Bulkhead** | Separate thread/connection pools per dependency | one slow dependency shouldn't eat all threads |
| **Load shedding** | Reject (429/503) beyond capacity, prioritize important traffic | overload protection |
| **Rate limiting** | Per user/IP/API key at the edge | abuse, fairness ([case study](../03-case-studies/02-rate-limiter.md)) |
| **Backpressure** | Slow producers when consumers lag (bounded queues) | async pipelines |
| **Graceful degradation** | Serve stale cache, drop non-critical features, default values | dependency outage |
| **Idempotency** | Safe retries | see [API design](14-api-design-and-idempotency.md) |
| **Health checks + auto-replace** | Orchestrator restarts/replaces unhealthy instances | always |

### Graceful degradation examples (have 2 ready for your design)
- Recommendation service down → show "popular" instead of personalized.
- Cache cluster down → serve from DB with aggressive load shedding, not 100% errors.
- Search down → feed still loads; search box shows "temporarily unavailable".
- Fan-out lag → feeds a few minutes stale, with a banner; posting still works.

## Failure-mode checklist for deep dives

For each component ask: *what if it's slow? dead? returns garbage? comes back after being dead (zombie)?*
- DB leader dies → failover (how long? what's lost?).
- Queue backs up → lag alert, scale consumers, shed low-priority work.
- One region dies → DNS/anycast failover; is data replicated there? RPO/RTO numbers.
- A deploy is bad → canary (1% → 10% → 100%), automatic rollback on SLO breach, feature flags.
- Thundering herd after an outage → jittered reconnects, warm caches gradually, admission control.

## Safe change
- **Canary / blue-green / rolling** deploys; **feature flags** to decouple deploy from release; **schema migrations** that are backward compatible (expand → migrate → contract); **shadow traffic** for risky rewrites.

## Capacity & cost (staff-level bonus)
- Headroom target (~50% utilization at peak), autoscaling signals (CPU for stateless, lag for consumers), and the one line "the biggest cost here is [egress / storage / GPU], so I'd [CDN / tiering / batching]."

## AI-serving flavor (2026)
If asked to design an LLM-backed feature: GPU inference is the expensive, slow, bursty dependency → **queue + batching**, **token streaming via SSE**, **semantic cache** for repeated prompts, **fallback to a smaller model** when latency SLO is at risk, **rate limits per tenant by tokens not requests**, and guardrails as a separate, cheap pre/post-filter stage.

## In the interview, say

- "I'll monitor p99 latency, error rate, cache hit rate, and Kafka consumer lag; alert on SLO burn, not CPU."
- "Every cross-service call has a timeout, retries with jittered backoff, and a circuit breaker; pools are bulkheaded per dependency."
- "If the ranking service is down we degrade to chronological order — the feed never goes blank."
- "Rollout is canary with automatic rollback on error-rate increase; the new column is added in an expand/contract migration."
