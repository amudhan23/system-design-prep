# Company Guides — how the round differs, what's reported to be asked

Compiled from candidate reports, coaching-platform guides and company interview pages as of late 2026. Formats change; confirm with your recruiter. The *shape* of each company's round is stable; the specific questions rotate.

## At a glance

| Company | Rounds (senior) | Length | Flavor | What they weight |
|---|---|---|---|---|
| **Meta** | 1 system design **or** product architecture (E5); 2 at E6 | 45 min | Product-shaped: things Meta builds | Driving, API/data model clarity, tradeoffs, scale numbers, "what would you monitor" |
| **Google** | 1 at L4–L5; up to 3 at L5+ | 45–60 min | Infra-shaped; "now build the component you proposed" | Depth, first-principles reasoning, handling ambiguity, Google-scale numbers |
| **Amazon** | 1 (SDE-II) to 2 (SDE-III/L6); sometimes merged with LP questions | 60 min | AWS-shaped; operations and ownership | Dive Deep, ownership of failure modes, cost, pragmatic choices, LPs woven in |
| **Apple** | 1–2, team-dependent | 45–60 min | Team-specific (services, media, privacy) | Privacy/security awareness, correctness, pragmatism |
| **Netflix** | 1–2 | 60 min | Streaming/platform; strong opinions welcome | Senior judgment, "what would you *not* build", operational maturity |
| **Microsoft** | 1 | 45–60 min | Mixed; often Azure-shaped | Fundamentals, clear communication, tradeoffs |
| **Stripe** | 1–2 (plus "integration"/API design) | 60 min | Correctness, APIs, money | Idempotency, consistency, API ergonomics, failure handling |
| **OpenAI / Anthropic / AI labs** | 1–2 | 60 min | Infra + ML-serving shaped | Throughput/latency under GPU constraints, queueing, reliability, evals/safety plumbing |
| **Uber / Lyft / DoorDash** | 1–2 | 45–60 min | Geo + real-time + marketplace | Proximity, matching correctness, real-time fan-out |
| **Startups (Series B+)** | 1 | 60 min | Practical: "design what you'd ship this quarter" | Pragmatism, cost, speed, honesty about scale |

## Meta

- **Two round types.** *System design* = scale/infra: feed, messenger, live comments, ad click counting, privacy/permissions systems, search. *Product architecture* = API and data-model first, with scale as the follow-up: "design the backend for Instagram Stories / Marketplace / Events". **Ask your recruiter which one** — the rubric differs (product architecture penalizes jumping to Kafka before the API exists).
- E5 onsite (2026): two coding (one AI-assisted), one design, one behavioral. E6: two design rounds.
- Reported questions: News feed · Instagram Stories · Messenger / WhatsApp · Live comments · Post search · Privacy/visibility system ("who can see this post") · Ads click aggregation · Notifications · Top-K trending · Typeahead · Marketplace · Nearby friends · Proximity service.
- What stands out: **drive the whole hour**; explicit API with correct auth; precise about consistency where it matters; name the tradeoff on every component; finish with monitoring. Interviewers probe hot keys (celebrities), fan-out, and "what happens when X is down".
- Repo coverage: [03 feed](../03-case-studies/03-news-feed.md), [04 chat](../03-case-studies/04-chat-whatsapp.md), [19 live comments](../03-case-studies/19-live-comments.md), [20 post search](../03-case-studies/20-post-search.md), [13 ad clicks](../03-case-studies/13-ad-click-aggregator.md), [10 notifications](../03-case-studies/10-notification-system.md), [16 top-K](../03-case-studies/16-top-k-heavy-hitters.md), [14 typeahead](../03-case-studies/14-search-autocomplete.md), Instagram/Tinder/Yelp in [sketches](../03-case-studies/21-quick-sketches.md).

## Google

- The signature move: you say "I'll use a distributed queue/KV store/lock service" and the interviewer says "great — design it." Be ready to go one level down on every box ([12 KV store](../03-case-studies/12-distributed-kv-store.md), [8 queues](../01-fundamentals/08-message-queues.md), [15 locks](../01-fundamentals/15-distributed-transactions.md)).
- Often a shared doc rather than a whiteboard; written clarity matters. Interviewers push on numbers ("how many machines?"), failure handling, and consistency models.
- Reported questions: Google Docs · Web crawler · Distributed KV / cache · Distributed job scheduler · Top-K · Search autocomplete · YouTube · Google Maps/ETA · Metrics/monitoring · Calendar · Distributed file system · Rate limiter · Drive.
- What stands out: first-principles reasoning, honest about what you don't know, estimation discipline, discussing consistency/consensus correctly (don't hand-wave Paxos).
- Repo coverage: [09 docs](../03-case-studies/09-google-docs.md), [11 crawler](../03-case-studies/11-web-crawler.md), [12 KV](../03-case-studies/12-distributed-kv-store.md), [17 scheduler](../03-case-studies/17-job-scheduler.md), [16 top-K](../03-case-studies/16-top-k-heavy-hitters.md), [05 YouTube](../03-case-studies/05-youtube.md), metrics/maps in [sketches](../03-case-studies/21-quick-sketches.md).

## Amazon

- Interviewer is often a Bar Raiser or senior engineer; the LPs show up as probes: *Dive Deep* ("what exactly happens on failure?"), *Insist on the Highest Standards* ("how do you know it works?"), *Frugality* ("is that the cheapest way?"), *Ownership* ("who gets paged?").
- Expect AWS-equivalents to be welcome (SQS, DynamoDB, S3, Kinesis) but justify them like any technology.
- Reported questions: Amazon product page / inventory · Order processing / fulfillment workflow · Prime Video · Alexa backend · Rate limiter · Notification system · Warehouse robotics scheduling · Payment/ledger · Top sellers (top-K) · Recommendation infra · Log processing / metrics.
- What stands out: operational maturity (metrics, alarms, runbooks), explicit failure modes, cost awareness, and simple-first designs with a scaling path.
- Repo coverage: [18 payments](../03-case-studies/18-payment-system.md), [17 scheduler](../03-case-studies/17-job-scheduler.md), [07 multi-step](../06-patterns/07-multi-step-processes.md), [10 notifications](../03-case-studies/10-notification-system.md), [16 top-K](../03-case-studies/16-top-k-heavy-hitters.md), hotel/inventory in [08 Ticketmaster](../03-case-studies/08-ticketmaster.md) and [sketches](../03-case-studies/21-quick-sketches.md).

## Stripe / fintech

- Correctness first: idempotency keys, exactly-once effects, ledgers, reconciliation, API versioning and ergonomics (they will read your API like a code review).
- Reported questions: Payment processing · Idempotent API layer · Webhook delivery system · Ledger · Rate limiter · Subscription billing · Fraud scoring pipeline.
- Repo coverage: [18 payments](../03-case-studies/18-payment-system.md), [14 API & idempotency](../01-fundamentals/14-api-design-and-idempotency.md), [10 notifications (webhooks)](../03-case-studies/10-notification-system.md), [02 rate limiter](../03-case-studies/02-rate-limiter.md).

## AI labs & AI-product teams (2026)

- "Design the serving platform for an LLM product", "design ChatGPT", "design a RAG system for internal docs", "design an agent that acts on a user's behalf with guardrails", "design an evaluation pipeline", "design a distributed training job orchestrator".
- What they probe: tokens as the unit of cost/limits, TTFT and tokens/s SLOs, continuous batching and KV-cache limits, queueing and priority under GPU scarcity, semantic caching, streaming reliability (resume), fallback models, safety filters as separate stages, observability of quality (evals) not just latency.
- Repo coverage: [LLM serving appendix](../03-case-studies/13-ad-click-aggregator.md#appendix--the-2026-ai-variant-design-an-llm-inferenceserving-platform), ChatGPT app in [sketches](../03-case-studies/21-quick-sketches.md), [vector DBs](../07-key-technologies/README.md#vector-databases), [16 observability](../01-fundamentals/16-observability-and-resilience.md).

## Uber / Lyft / DoorDash / Instacart

- Geo + real-time + marketplace correctness. Reported: Ride matching · Driver location · ETA · Surge · Delivery dispatch · Inventory per store · Live order tracking · Fraud.
- Repo coverage: [06 Uber](../03-case-studies/06-uber.md), [08 proximity](../06-patterns/08-proximity.md), local delivery in [sketches](../03-case-studies/21-quick-sketches.md).

## The universal rubric (what every company grades)

| Dimension | What earns the top mark |
|---|---|
| Problem navigation | scoped in 5 min, named the hard part, managed time, reached deep dives |
| Solution design | end-to-end works; each component justified; appropriate (not maximal) complexity |
| Technical depth | deep dives reach failure modes and internals; correct use of consistency/queue/cache concepts |
| Communication | drives, narrates, checks in, takes hints, disagrees with reasons |
| Operational maturity | metrics, alerts, degradation, rollout, cost |

See [00-interview-framework](../00-interview-framework/README.md) for how to hit each one in 45 minutes.
