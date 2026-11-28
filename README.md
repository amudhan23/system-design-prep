# System Design Interview Prep

> **📖 Read it as a website:** https://amudhan23.github.io/system-design-prep/ (sidebar, search, dark mode)
> **⏱ Practice app:** https://amudhan23.github.io/system-design-prep/practice/ — 45-min interview timer with phase checklist, 200+ flashcards (spaced repetition), mistakes log, progress tracker. Runs entirely in your browser.

A self-contained, diagram-first study repo for cracking senior-level (L5 / E5 / SDE-III) system design interviews at FAANG-tier companies. Every concept has a picture. Every case study is a full 45-minute answer you could actually give, graded the way interviewers grade: **Bad → Good → Great** ladders and explicit mid / senior / staff expectations.

> **How diagrams work here:** every diagram is written in [Mermaid](https://mermaid.js.org) directly inside the markdown, so GitHub renders them natively — no image files needed to read this repo. Pre-rendered SVG/PNG copies live in [`diagrams/`](diagrams/) for Anki cards, Notion, printing, etc. Animated GIFs of the trickiest flows are in [`diagrams/gifs/`](diagrams/gifs/).

---

## Start here

| If you have... | Do this |
|---|---|
| **1 week** | Read [00-interview-framework](00-interview-framework/README.md) → [06-patterns](06-patterns/README.md) (all 8, ~1 h) → [02-estimation](02-estimation/README.md) → do 4 case studies out loud: [URL shortener](03-case-studies/01-url-shortener.md), [Rate limiter](03-case-studies/02-rate-limiter.md), [News feed](03-case-studies/03-news-feed.md), [Chat](03-case-studies/04-chat-whatsapp.md) → skim your target in [08-company-guides](08-company-guides/README.md) |
| **3 weeks** | Weeks 1–3 of the schedule below |
| **6 weeks** (recommended) | Full schedule below |

## Repo map

```
00-interview-framework/   The 45-minute answer template, what gets graded at each level, anti-patterns
01-fundamentals/          One page per building block — each with a diagram and "when to say this in an interview"
02-estimation/            Back-of-envelope cheat sheet + worked examples
03-case-studies/          20 classic problems as complete interview answers + 14 one-screen sketches
04-tradeoffs-cheatsheet/  Side-by-side comparison tables (SQL vs NoSQL, push vs pull, ...)
05-resources/             Platforms, books, YouTube — compared with current prices, what's worth paying for
06-patterns/              The 8 recurring problem shapes, each with a Bad → Good → Great ladder
07-key-technologies/      Redis, Kafka, Cassandra, DynamoDB, Postgres, ES, Flink, etcd, Temporal, S3, CDN, Spanner, OLAP, vector DBs — when, limits, probes
08-company-guides/        Meta / Google / Amazon / Stripe / AI labs / Uber: round formats and reported questions
diagrams/                 Rendered SVG/PNG of every diagram + animated GIFs
```

## The 6-week schedule

Each week is ~8–10 hours. **The single most important habit: after week 2, practice every case study out loud, with a timer, drawing on a whiteboard/Excalidraw — never just read.**

| Week | Theme | Read | Practice (out loud, 45 min timer) |
|---|---|---|---|
| **1** | Framework + patterns + fundamentals I | [Framework](00-interview-framework/README.md), [Patterns](06-patterns/README.md), [Estimation](02-estimation/README.md), fundamentals: [Load balancing](01-fundamentals/01-load-balancing.md), [Caching](01-fundamentals/02-caching.md), [CDN](01-fundamentals/03-cdn.md), [DB replication](01-fundamentals/04-database-replication.md), [DB sharding](01-fundamentals/05-database-sharding.md) | [URL shortener](03-case-studies/01-url-shortener.md), [Rate limiter](03-case-studies/02-rate-limiter.md) |
| **2** | Fundamentals II | [CAP / consistency](01-fundamentals/06-consistency-and-cap.md), [Consistent hashing](01-fundamentals/07-consistent-hashing.md), [Message queues](01-fundamentals/08-message-queues.md), [Storage engines & indexes](01-fundamentals/09-storage-engines-and-indexes.md), [Realtime: WebSockets/SSE/polling](01-fundamentals/10-realtime-communication.md) | [News feed](03-case-studies/03-news-feed.md), [Chat](03-case-studies/04-chat-whatsapp.md) |
| **3** | Fundamentals III + media | [Blob storage](01-fundamentals/11-blob-storage.md), [Search & indexing](01-fundamentals/12-search-and-inverted-index.md), [Geospatial](01-fundamentals/13-geospatial-indexing.md), [API design & idempotency](01-fundamentals/14-api-design-and-idempotency.md), [Distributed transactions](01-fundamentals/15-distributed-transactions.md) | [YouTube](03-case-studies/05-youtube.md), [Uber](03-case-studies/06-uber.md), [Dropbox](03-case-studies/07-dropbox.md) |
| **4** | Hard problems | [Tradeoffs cheatsheet](04-tradeoffs-cheatsheet/README.md), [Key technologies](07-key-technologies/README.md), [Observability & resilience](01-fundamentals/16-observability-and-resilience.md) | [Ticketmaster](03-case-studies/08-ticketmaster.md), [Google Docs](03-case-studies/09-google-docs.md), [Notification system](03-case-studies/10-notification-system.md), [Payment system](03-case-studies/18-payment-system.md) |
| **5** | Infrastructure-flavored problems (Google/Amazon love these) | [Company guide](08-company-guides/README.md) for your target; re-read fundamentals you struggled with | [Web crawler](03-case-studies/11-web-crawler.md), [Distributed KV store](03-case-studies/12-distributed-kv-store.md), [Ad click aggregator](03-case-studies/13-ad-click-aggregator.md), [Job scheduler](03-case-studies/17-job-scheduler.md), [Top-K](03-case-studies/16-top-k-heavy-hitters.md) |
| **6** | Mocks + breadth | nothing new | 4–6 full mocks (AI mocks for reps, 1–2 human mocks for signal — see [resources](05-resources/README.md)). [Live comments](03-case-studies/19-live-comments.md), [Post search](03-case-studies/20-post-search.md), [Autocomplete](03-case-studies/14-search-autocomplete.md), [Leaderboard](03-case-studies/15-leaderboard.md) as 30-min runs; 20-min [quick sketches](03-case-studies/21-quick-sketches.md). Redo your 3 weakest. |

## How to practice a case study (the loop that actually works)

```mermaid
flowchart LR
    A[Read the problem\ntitle ONLY] --> B[Set 45-min timer\nanswer out loud,\ndrawing as you go]
    B --> C[Read the repo's\nworked answer]
    C --> D[Diff: what did\nyou miss / get wrong?]
    D --> E[Write 3 bullets\nin your own\nmistakes log]
    E --> F{A week later}
    F --> A
```

Keep a `my-mistakes.md` in this repo. After 10 case studies it becomes the most valuable file you own — the patterns in it are *your* gaps, not a generic checklist.

## What "senior" looks like (the bar in one table)

| Dimension | Mid-level (L4) | Senior (L5) — the target | Staff (L6) |
|---|---|---|---|
| Driving | Needs prompts | **Drives the whole hour unprompted**, manages time | Also reframes the problem |
| Requirements | Lists features | **Narrows scope, names the 1–2 hard parts early** | Challenges premise, product sense |
| Numbers | Vague | **Estimates QPS/storage and uses them to justify choices** | Same, plus cost |
| Design | Boxes connected | **Every box justified; names real tech (Kafka, Redis, Cassandra) with *why*** | Also what you'd build vs buy |
| Deep dives | Surface | **2–3 deep dives into the hard parts, with failure modes** | Deep dives into novel territory |
| Tradeoffs | "It depends" | **Specific: "X over Y because our read:write is 100:1"** | Quantified, with migration path |
| Ops | Not mentioned | **Mentions monitoring, failure, degradation** | Rollout, on-call, cost |

See [00-interview-framework](00-interview-framework/README.md) for the full rubric.

## Contributing to your own copy

- Add your mistakes log and your own re-drawings of the diagrams — redrawing from memory is the best retention technique there is.
- To re-render diagrams after editing: `python3 scripts/render_diagrams.py` (needs `npm i -g @mermaid-js/mermaid-cli`).
- To rebuild the practice app's flashcards/problem list after editing content: `python3 scripts/build_practice.py`.
- To run the website locally: `python3 -m http.server 8000` in the repo root, then open http://localhost:8000 (no build step — Docsify renders the markdown directly; all JS is vendored in `assets/vendor/`).

---
*Built Nov 2026. Resource prices in `05-resources` were checked then and will drift.*
