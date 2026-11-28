# Case Studies — 20 full interview answers + 14 quick sketches

Each one is written as a complete 45-minute answer following the [framework](../00-interview-framework/README.md): requirements → estimates → API → data model → high-level design → 2–3 deep dives → wrap-up → follow-ups.

**How to use:** read only the title. Set a 45-minute timer. Answer out loud while drawing. *Then* read the page and diff against what you said. Log your gaps in `my-mistakes.md`.

| # | Problem | Difficulty | What it really tests | Signature deep dive |
|---|---|---|---|---|
| 01 | [URL shortener](01-url-shortener.md) | ★☆☆ | Clean execution of the full framework | Key generation; 301 vs 302 |
| 02 | [Rate limiter](02-rate-limiter.md) | ★★☆ | Algorithms + distributed atomic counters | Token bucket vs sliding window; Redis Lua atomicity |
| 03 | [News feed](03-news-feed.md) | ★★☆ | Read-heavy fan-out; caching | Fan-out on write vs read; the celebrity problem |
| 04 | [Chat (WhatsApp)](04-chat-whatsapp.md) | ★★★ | Real-time + stateful connections + write-heavy store | Connection registry & routing; ordering & at-least-once |
| 05 | [YouTube](05-youtube.md) | ★★☆ | Media pipeline + CDN | Chunked parallel transcoding DAG; adaptive bitrate |
| 06 | [Uber](06-uber.md) | ★★★ | Geo index under heavy writes; consistent matching | Cell-sharded Redis GEO; conditional write for no double-assign |
| 07 | [Dropbox](07-dropbox.md) | ★★★ | Chunking/dedup/delta sync; metadata consistency | Content-defined chunking; change-log sync cursor; conflicts |
| 08 | [Ticketmaster](08-ticketmaster.md) | ★★★ | Strong consistency under a thundering herd | Conditional update / row lock; virtual waiting room |
| 09 | [Google Docs](09-google-docs.md) | ★★★ | Concurrent edit merging; stateful sequencer | OT vs CRDT; per-doc session with durable op log |
| 10 | [Notification system](10-notification-system.md) | ★★☆ | Async pipeline hygiene | Priority isolation; dedup + idempotent provider calls |
| 11 | [Web crawler](11-web-crawler.md) | ★★★ | Distributed pipeline with politeness and dedup | URL frontier (front/back queues); Bloom + SimHash |
| 12 | [Distributed KV store](12-distributed-kv-store.md) | ★★★ | Build-the-database (Dynamo) | Quorums, versioning, hinted handoff, Merkle repair, LSM |
| 13 | [Ad click aggregator](13-ad-click-aggregator.md) | ★★★ | Stream processing with money-grade correctness | Event time + watermarks; hot-key two-stage agg; lambda vs kappa. **Appendix: LLM serving platform** |
| 14 | [Search autocomplete](14-search-autocomplete.md) | ★★☆ | Keeping it simple; offline/online split | Trie with cached top-K vs precomputed prefix table |
| 15 | [Leaderboard](15-leaderboard.md) | ★★☆ | Right data structure, then scaling it | Redis ZSET; sharding by score vs hash; approximate rank |
| 16 | [Top-K / heavy hitters](16-top-k-heavy-hitters.md) | ★★★ | Exact vs approximate; windowed counting at firehose scale | Count-min sketch + heap, partition-merge; fast/slow paths |
| 17 | [Job scheduler](17-job-scheduler.md) | ★★★ | Effectively-once execution; leases; the 09:00 herd | `SKIP LOCKED` polling; unique run rows; lease + reaper + fencing |
| 18 | [Payment system](18-payment-system.md) | ★★★ | Money-grade correctness with a flaky partner | Three idempotency boundaries; unknown-outcome; double-entry ledger; reconciliation |
| 19 | [Live comments](19-live-comments.md) | ★★★ | Fan-out to a million viewers of one stream | Route by stream, batch + sample, cached-pull hybrid |
| 20 | [Post search](20-post-search.md) | ★★★ | Building search from primitives under a firehose | Inverted index with two sort orders; time/doc sharding; batched engagement |
| 21 | [Quick sketches ×14](21-quick-sketches.md) | ★★☆ | Yelp, Instagram, Tinder, Strava, Robinhood, auction, price tracker, news aggregator, local delivery, distributed cache, online judge, metrics, ChatGPT app, hotel booking, Maps | one screen each: shape → design → the deep dive → the trap |

## Patterns that recur (recognize them, reuse them)

| Pattern | Appears in |
|---|---|
| Hybrid push/pull fan-out | News feed, chat large groups, notifications in-app |
| Stateful connection tier + registry + pub/sub | Chat, Uber live tracking, Google Docs, notifications |
| Conditional write / version column for correctness | Ticketmaster, Uber matching, Dropbox commits, notifications `SENDING` |
| Outbox + CDC → Kafka → derived stores | Feed, Ticketmaster seat cache, search index, KV GSI |
| Pre-signed direct upload to blob + async processing | YouTube, Dropbox, chat media |
| Cell/geohash sharding for geo | Uber, Yelp variant |
| Event-time stream aggregation + idempotent upserts | Ad clicks, leaderboard trending, URL-shortener analytics |
| Precompute offline, serve read-only online | Autocomplete, feed ranking features, leaderboard top-10 |
| Admission control / waiting room / load shedding | Ticketmaster, rate limiter, LLM serving |
| Content-addressed, immutable chunks/segments + CDN | Dropbox, YouTube |

## Every problem page now ends with a **Level expectations** table (mid / senior / staff) — use it to calibrate how deep *you* need to go — and the harder ones include **Bad → Good → Great** ladders for the key deep dives, the same way strong interviewers grade.

See also: [06-patterns](../06-patterns/README.md) for the eight recurring shapes, and [07-key-technologies](../07-key-technologies/README.md) for the "why this tool" one-liners.
