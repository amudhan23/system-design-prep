# The Interview Framework — how to spend 45 minutes

The single biggest reason strong engineers fail system design rounds is not knowledge. It's **spending 20 minutes on a high-level diagram, never reaching a deep dive, and never making a tradeoff explicit**. The rubric rewards judgment and depth far more than component recall.

## The timeline

```mermaid
flowchart LR
    A["<b>0-5 min</b><br/>Requirements<br/>and scope"] --> B["<b>5-10 min</b><br/>Entities, API,<br/>estimates"]
    B --> C["<b>10-20 min</b><br/>High-level<br/>design"]
    C --> D["<b>20-38 min</b><br/>Deep dives<br/>(2-3)"]
    D --> E["<b>38-45 min</b><br/>Wrap: bottlenecks,<br/>ops, questions"]
    style D fill:#ffe9a8,stroke:#c90
```

| Phase | Time | What the interviewer is scoring |
|---|---|---|
| 1. Requirements | 0–5 | Can you narrow scope and find the hard part? |
| 2. Entities / API / numbers | 5–10 | Do you ground the design in data? |
| 3. High-level design | 10–20 | Does it work end-to-end, simply? |
| 4. Deep dives | 20–38 | **Depth and judgment — 60% of the score** |
| 5. Wrap-up | 38–45 | Operational maturity, self-awareness |

**Rule: by minute 20 you must have a working end-to-end design on the board.** It can be naive. Then you spend the rest of the time making the hard parts not-naive. Candidates who try to make it perfect on the first pass never get to deep dives.

---

## Phase 1 — Requirements (5 min)

Say out loud: *"Let me spend a few minutes scoping so we work on the hard parts."*

**Functional** — pick the 3 core features; explicitly defer the rest.
> "I'll focus on posting and reading the feed. I'll leave out ads, DMs, and search unless you want them."

**Non-functional** — this is where senior signal starts. Don't list generic words; *pick* and *justify*:

| Instead of... | Say... |
|---|---|
| "It should be scalable" | "Reads are 100× writes, so I'll optimize for read latency and accept slower writes" |
| "Highly available" | "Availability over consistency for the feed — a stale feed is fine, a down feed is not. But *payments* in this system need strong consistency." |
| "Low latency" | "Feed load under 200 ms p99; posting can take a second" |

Standard NFR checklist (pick 2–4 that *matter* for this problem):
- Availability vs consistency (per-feature, not global)
- Latency targets (p50/p99)
- Read/write ratio
- Scale: DAU, QPS, data size, growth
- Durability (can we ever lose data?)
- Fault tolerance / geo-distribution
- Security / privacy / compliance (if relevant)

**Then name the hard part.** *"The hard part here is fan-out for users with millions of followers; I'll make sure we deep-dive that."* Interviewers love hearing this in minute 4.

---

### Which kind of design interview is this?

Ask the recruiter (or the interviewer in minute 1). It changes what you lead with:

| Type | Lead with | Typical prompt | Grader cares most about |
|---|---|---|---|
| **System design** (infra/scale) | NFRs, numbers, the hard scaling part | "Design WhatsApp at 1B users" | fan-out, storage, consistency, failure modes |
| **Product architecture / product design** (Meta) | API + data model + user flows, *then* scale | "Design the backend for Instagram Stories" | clean entities/API, correct auth, how features map to data, then tradeoffs |
| **Infra component** (Google) | the component's contract, then internals | "Design a distributed cache / job scheduler / KV store" | internals, consistency, failure detection, "build it, don't buy it" |
| **ML / AI system design** | data → features → model serving → feedback loop | "Design a recommendation / LLM serving system" | serving architecture, latency/cost, evaluation, safety |

Same framework for all four; the time budget shifts toward the column the type cares about.

## Phase 2 — Core entities, API, estimates (5 min)

**Entities:** 3–6 nouns. `User`, `Post`, `Follow`. Don't write full schemas yet — list the names, note the one or two relationships that matter (`Follow` is `User → User`), and expect to add fields as the design evolves. Writing the entities before the API keeps the API honest (every endpoint touches a listed entity).

**API:** the 2–4 calls that matter, REST-ish:
```
POST /posts            {text, media_ids}        -> {post_id}
GET  /feed?cursor=&limit=                       -> {posts[], next_cursor}
```
Mention pagination (cursor, not offset), auth is in a header (don't pass user_id as a parameter — classic mistake), and idempotency keys on writes.

**Estimates:** 2 minutes, not 10. Only compute numbers that *change a decision*:
- QPS (peak = 2–3× average) → do I need more than one DB? Cache?
- Storage over 5 years → does it fit on one machine? Need blob storage?
- Bandwidth → CDN?

**Data flow (optional, 2 min):** for pipeline-shaped systems (crawler, ad-click aggregation, transcoding, ETL, a payment), write the ordered steps that turn input into output *before* drawing boxes — "ingest → dedupe → window-count → store → serve". The boxes then fall out of the steps. Skip it for request/response products (feed, chat); say you're skipping it.

See [02-estimation](../02-estimation/README.md). Round aggressively. Say the conclusion: *"~10k write QPS, ~1M read QPS → single-leader Postgres can't serve reads, so we'll need a cache layer and read replicas."*

---

## Phase 3 — High-level design (10 min)

Draw the simplest thing that satisfies every functional requirement. Walk each API call through the diagram.

```mermaid
flowchart LR
    C[Client] --> LB[Load balancer]
    LB --> API[API servers\nstateless]
    API --> Cache[(Cache)]
    API --> DB[(Primary DB)]
    API --> Q[[Message queue]]
    Q --> W[Workers]
    W --> DB
    API --> Blob[(Blob storage)]
    CDN[CDN] --> Blob
    C --> CDN
```

Rules for this phase:
- **Narrate the request flow** for each core API: "User posts → API validates → writes to DB → publishes event → fan-out workers..."
- **Name real technologies** with one-phrase reasons: "Cassandra here because writes are append-only and we need linear write scaling."
- Don't deep dive yet. If you catch yourself explaining LSM trees in minute 14, stop: *"I'll come back to that in the deep dive."*
- Check in: *"Does this cover what you wanted before I go deeper?"*

---

## Phase 4 — Deep dives (18 min) — where you pass or fail

Pick 2–3. Priority order:
1. **The hard part you named in phase 1.**
2. **Whatever the interviewer steers toward.** (They're telling you what's on their rubric.)
3. The biggest bottleneck from your estimates.

A deep dive has a shape. Use it every time:

```mermaid
flowchart LR
    P[State the problem\nwith a number] --> O[Option A vs B\n2-3 options]
    O --> T[Tradeoffs\nin THIS system's terms]
    T --> D[Decide + justify]
    D --> F[Failure modes\nwhat breaks, how we detect, how we degrade]
```

> "Fan-out: a celebrity with 50M followers would mean 50M cache writes per post — at 10k posts/sec from celebrities that's impossible synchronously. Option A: fan-out on write for everyone. Option B: fan-out on read. Option C: hybrid — precompute for normal users, merge celebrity posts at read time. I'd pick C because 99.9% of users have <1k followers, so A is right for them, and the 0.1% can be merged in at read time from a small, hot cache. Failure mode: the fan-out queue backs up during a viral event → feeds go stale → we monitor queue lag and shed by delaying fan-out for low-activity users first."

Common deep-dive topics that come up regardless of problem:
- Hot keys / hot partitions (celebrity, viral item, flash sale)
- Consistency where it matters (double-booking, double-charging, double-sending)
- What happens when a component dies mid-operation (idempotency, retries, outbox)
- Scaling a single stateful bottleneck (the DB, the WebSocket server)
- Data retention / archival / cold storage

---

## Phase 5 — Wrap-up (7 min)

Unprompted, mention:
- **Bottlenecks & SPOFs:** "The one leader DB is the SPOF; I'd add a hot standby with automatic failover."
- **Observability:** key metrics (p99 latency, queue lag, cache hit rate, error rate), alerts, dashboards.
- **Degradation:** what gets turned off under load (feature flags, load shedding, serving stale).
- **What you'd do with more time:** 2–3 items. Shows you know the design's limits.

Then: *"What would you like me to go deeper on?"*

---

## The rubric (what's actually written down)

Companies don't publish rubrics, but the consistent dimensions coaches report:

| Dimension | Weight (approx) | What earns points |
|---|---|---|
| **Judgment / problem navigation** | ~30% | Scoping, finding the hard part, time management, picking the *right* tradeoffs for *these* requirements |
| **Technical depth** | ~30% | Deep dives that go to failure modes; knowing how components work underneath |
| **Operational maturity** | ~20% | Monitoring, failure handling, rollout, degradation, cost awareness |
| **Communication** | ~20% | Driving, narrating, checking in, clear diagrams, handling pushback |

---

## Anti-patterns that fail senior candidates

| Anti-pattern | Why it fails | Fix |
|---|---|---|
| Jumping to the diagram in minute 1 | Judgment penalty: can't scope → over/under-engineer | 5 minutes of requirements, always |
| "We'll use microservices / Kafka / Kubernetes" with no reason | Buzzword without justification = no judgment signal | Every tech gets a "because" |
| Over-engineering the first pass | Never reach deep dives | Naive end-to-end by minute 20 |
| "It depends" without saying on what | Not a tradeoff | "X because our read:write is 100:1. If writes dominated, I'd do Y." |
| Monologuing for 10 minutes | Interviewer can't steer; communication penalty | Check in every 3–5 minutes |
| Ignoring the interviewer's hint | They're telling you the rubric item | Follow the hint immediately |
| Passing `user_id` in the API body | Security red flag | It comes from the auth token |
| No failure modes | Depth capped at mid-level | Every deep dive ends with "what breaks" |
| Defensive about pushback | Collaboration signal | "Good point — that breaks when X. Let me adjust." |
| Silence while thinking | Looks stuck | "Give me 20 seconds to think about the write path." |

---

## The one failure per level

| Level | The most common way candidates at this level fail | Fix |
|---|---|---|
| Mid-level (L4) | **No working end-to-end design by minute 20** — usually a time-management failure disguised as thoroughness | the 20-minute checkpoint; naive first, harden later |
| Senior (L5) | Waits to be *asked* about weaknesses instead of proactively naming and fixing them | "The weak point here is X; let me deep-dive it" before the interviewer does |
| Staff (L6) | Over-designs; can't say what they'd cut; no product/cost judgment | lead with what you'd *not* build and why; quantify |

## Patterns and ladders

Most problems are 2–4 of the eight shapes in [06-patterns](../06-patterns/README.md). Name the shape early ("this is contention plus large blobs"), then for each deep dive present a **Bad → Good → Great** ladder and pick the rung the requirements justify. Saying the rung you're *not* taking, and why, is judgment signal.

## Handling pushback

Interviewers push on purpose. The right responses:
- **They're right:** "Yes — that fails when X. Let me change Y." Then change it. Don't over-apologize.
- **You're right:** "I think it holds because X. But if the assumption were Y, you'd be right and I'd do Z." Hold your ground with reasons, offer the alternative.
- **Not sure:** "I'm not certain. My instinct is X because Y. Can I reason through it?" Then reason out loud.

## The 30-second pre-interview checklist

- [ ] Timer visible. Phase boundaries at 5 / 10 / 20 / 38 min.
- [ ] Drawing tool ready (Excalidraw / company's tool) — practiced in it beforehand.
- [ ] Mental list: requirements → entities/API/numbers → HLD → deep dives → wrap.
- [ ] One sentence prepared: "Let me scope this first so we spend time on the hard parts."
- [ ] Remember: you drive. Interviewer's silence is not disapproval.
