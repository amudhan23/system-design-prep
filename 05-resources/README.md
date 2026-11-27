# Resources — what's actually worth your time and money

Checked November 2026. Prices drift; treat them as ballpark. The verdicts are opinionated on purpose.

## TL;DR — the minimum viable stack

1. **Free, read first:** Hello Interview's *System Design in a Hurry* (the single best free interview-specific course) + this repo.
2. **One book:** Alex Xu, *System Design Interview Vol. 1* (and Vol. 2 if targeting senior+). DDIA for fundamentals if you have >4 weeks.
3. **One video channel:** Jordan Has No Life (senior depth) or Hello Interview's YouTube (interview structure).
4. **Practice:** AI mocks for reps (cheap/free), then 1–2 human mocks in the final week for calibrated signal.

Everything else is optional.

---

## Platforms

| Platform | What it is | Price (Nov 2026) | Verdict |
|---|---|---|---|
| **Hello Interview** | Free written course + premium guided practice, AI mocks, company guides | Free core; Premium ~$47/mo, ~$279 lifetime (list $59 / $349, ~20% promo usually on) | **Best free starting point.** Written by FAANG hiring managers, dense and interview-scoped — it deliberately stops at the depth you can cover in 45 min. Note: human 1:1 mocks ended May 31 2026 — practice is AI-only now. Premium is worth it if you like their teaching and want the company-level guides (Meta/Google/Amazon/etc.). |
| **ByteByteGo** (Alex Xu) | Visual courses; includes both System Design Interview books + ML/GenAI/OOD design | ~$60–100/yr | **Best visuals.** Great for building intuition fast. Weaker on the interview *hour* itself (pacing, what to say). Buy if you're a visual learner; otherwise the books alone suffice. |
| **DesignGurus — Grokking the System Design Interview** | Case-study course, ~30 problems, trade-offs section, "master template" | ~$59 one-time (course) ; mocks $159–215 | **Best if the interview is weeks away** and you want one structured path. The "original Grokking". Their blog comparisons are self-published — read with that in mind. |
| **Educative — Grokking the Modern System Design Interview** | Interactive text course (the *other* Grokking) | Educative subscription (~$15–20/mo annual) | Fine if you already pay for Educative. More RADIO-framework / building-blocks oriented. Don't buy a subscription just for it. |
| **Exponent** | Video courses + peer mocks + company guides | ~$150/yr | Good company-specific guides (their Meta/Google system design pages are solid and free). Peer mocks are hit-or-miss. |
| **interviewing.io** | Anonymous mocks with real FAANG engineers | ~$225+/mock; L6+ tier $500+ | **Best human mock signal, most expensive.** Not a learning platform — use only once you're already decent. One or two in the final week. |
| **DesignGurus mocks** | 60-min mock with FAANG+ engineer | $159 (general) / $215 (target company) | Reasonable middle-priced human mock. |
| **Codemia.io** | Practice problems with structured solutions, community | Free tier + paid | Good for *solo* reps with a "fill in the design" format. |
| **bugfree.ai / CoPilot Interview / PracHub** | AI mock interviewers, question banks of recently-asked questions | Free tiers; paid ~$20–40/mo | AI mocks are now good enough for **reps and pacing**. Use these for volume; humans for calibration. PracHub is useful for "what did Company X ask last month". |
| **Pramp (now Exponent Practice)** | Free peer-to-peer mocks | Free | Free, but your partner is usually as lost as you. OK for practicing talking out loud. |

### Which to pay for, by situation

```mermaid
flowchart TD
    A{Interview when?} -->|< 2 weeks| B[Hello Interview free course\n+ this repo\n+ 1 human mock]
    A -->|2-6 weeks| C{Learning style?}
    C -->|Visual| D[ByteByteGo\n+ Alex Xu Vol 1]
    C -->|Structured path| E[Grokking - DesignGurus\nor Hello Interview Premium]
    C -->|Deep / senior+| F[DDIA + Jordan Has No Life\n+ Alex Xu Vol 2]
    A -->|> 6 weeks| F
    B & D & E & F --> G[Final week:\nAI mocks daily\n1-2 human mocks]
```

---

## Books

| Book | Best for | How to use it for interviews |
|---|---|---|
| **System Design Interview — An Insider's Guide, Vol. 1** (Alex Xu, 2020) | First interview book. 16 case studies in the exact interview format. | Read cover to cover. Ch. 1–3 (scale from zero, estimation, framework) are mandatory. Then do each case study *before* reading his answer. |
| **System Design Interview Vol. 2** (Alex Xu & Sahn Lam, 2022) | Senior/staff. Harder problems: proximity service, ad click aggregation, hotel reservation, distributed email, S3-like storage, payment system, stock exchange. | The chapters map to real senior interview questions. Do these in weeks 4–5. |
| **Designing Data-Intensive Applications, 2nd ed.** (Kleppmann & Riccomini, O'Reilly, Mar 2026) | Fundamentals. The second edition (~650 pages) updates the 2017 classic. | Not an interview book — it's *why* the answers work. Priority chapters for interviews: Ch. 1 (trade-offs), Ch. 2 (reliability/scalability), Ch. 4 (storage & retrieval — B-trees vs LSM), Ch. 6 (replication), Ch. 7 (partitioning), Ch. 8 (transactions), Ch. 9 (trouble with distributed systems), Ch. 10 (consistency & consensus). Skip batch/stream chapters unless targeting data infra roles. 1st edition is still fine if you own it. |
| **Understanding Distributed Systems** (Roberto Vitillo) | Beginners who've never run a distributed service. Short, readable. | If DDIA feels heavy, read this first. |
| **Acing the System Design Interview** (Zhiyong Tan, Manning) | Mid-senior, more "how to communicate" than Xu. | Optional. Good chapter on non-functional requirements. |
| **Software Architecture: The Hard Parts** (Ford, Richards et al.) | Staff+ / architecture roles. Trade-off analysis. | Optional, more for real work than interviews. |

### DDIA → interview topic map

| Interview question | DDIA chapter (2nd ed.) |
|---|---|
| "Why LSM/Cassandra for write-heavy?" | 4 — Storage and Retrieval |
| "How does replication lag affect reads?" / read-your-writes | 6 — Replication |
| "How do you shard? Hotspots?" | 7 — Partitioning |
| "Is this transaction safe? Isolation?" | 8 — Transactions |
| "What happens on network partition / clock skew?" | 9 — The Trouble with Distributed Systems |
| "Linearizable? Consensus? Leader election?" | 10 — Consistency and Consensus |

---

## YouTube

| Channel | Best for | Watch |
|---|---|---|
| **Jordan Has No Life** | Senior/E5+ depth. Ex-Google, deepest free distributed-systems content. Dry humor. | "Systems Design Concepts" playlist (DDIA-based, ~2.0) first, then "System Design Questions 2.0". |
| **Hello Interview** | Interview structure; realistic walk-throughs in the format you'll be graded on. | Their full problem walk-throughs (Ticketmaster, Uber, WhatsApp, etc.). |
| **ByteByteGo** | Short, polished animations of single concepts. | Use as a visual refresher for fundamentals, not for interview pacing. |
| **Gaurav Sen** | Fundamentals for beginners; the original. | Consistent hashing, message queues, sharding videos. |
| **System Design Fight Club** | More advanced, staff-level discussion. | After the above. |
| **CodeKarle** | Ex-Facebook; real interview-question walk-throughs. | Database selection, Uber, WhatsApp. |
| **Hussein Nasser** | Backend internals (TCP, DB engines, proxies). | When an interviewer asks "but how does it work underneath". |

Engineering blogs worth reading one post from each: Netflix Tech Blog, Uber Engineering (H3, Ringpop, Schemaless), Discord ("how Discord stores trillions of messages"), Cloudflare (rate limiting, load balancing), Meta Engineering (TAO, Memcache paper), Dropbox (Magic Pocket), Shopify (flash sales).

Papers that interviewers love when name-dropped *correctly*: Dynamo (Amazon, 2007), Bigtable, GFS, Kafka, Raft ("In Search of an Understandable Consensus Algorithm"), TAO (Facebook), Scaling Memcache at Facebook.

---

## Company-specific notes (2026)

- **Meta (E5):** one system design *or* product architecture round in a 4-round onsite (two coding — one AI-assisted — one design, one behavioral). E6 gets two design rounds. Questions map to things Meta builds: news feed, Instagram stories, Messenger, live comments, privacy/permission systems, ads ranking infra. Product architecture rounds expect API & data-model focus; system design rounds expect scale/infra focus. Ask which one you're in.
- **Google (L5):** 45–60 min, 1 round at L4–L5, up to 3 at L5+. Google loves *infra* questions and "now build the thing you just proposed": if you say "put it in a message queue", be ready to design the queue. Design-a-distributed-KV-store, Google Docs, crawler, and "design X at Google scale" are common.
- **Amazon (SDE-III / L6):** system design is heavily weighted; be explicit about AWS-equivalents and about operational concerns (on-call, metrics, alarms). Leadership Principles bleed into design rounds ("Dive Deep", "Insist on Highest Standards").
- **Everywhere in 2026:** system design has moved *down* to mid-level loops, and "AI-flavored" questions ("design an LLM inference service", "design guardrails for an agent that acts for a user", "design RAG for internal docs") are showing up in general SWE loops. Have one AI-serving design in your pocket (see [case study 13's appendix](../03-case-studies/13-ad-click-aggregator.md) and the [resilience page](../01-fundamentals/16-observability-and-resilience.md)).

---

## Free GitHub repos

- `donnemartin/system-design-primer` — the canonical free fundamentals repo. Long; use as reference, not a curriculum.
- `ByteByteGoHq/system-design-101` — one-picture explanations.
- `karanpratapsingh/system-design` — compact course-style notes.
- `madd86/awesome-system-design-resources` — big link list.
- `InterviewReady/system-design-resources` — Gaurav Sen's curated list.
