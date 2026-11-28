# Case Study 21 — Quick Sketches: 14 more problems in one screen each

These are the problems that come up often but are **recombinations of the patterns and case studies you've already done**. For each: the shape, the 3-line design, the one deep dive the interviewer will steer toward, and the trap. Practice these as 20-minute sketches, not 45-minute runs.

---

## Yelp / nearby places (static proximity)

**Shape:** [proximity](../06-patterns/08-proximity.md) (static) + [scaling reads](../06-patterns/04-scaling-reads.md).
**Design:** businesses in Postgres + PostGIS (or geohash column) → read replicas; cell → business-ID lists cached in Redis; reviews/ratings in Postgres with cached aggregates; search by name/category via Elasticsearch (CDC-fed) with geo filter.
**Deep dive:** the query "within 5 km sorted by rating" = center cell + neighbors → filter by distance → rank by rating/distance; cache per (cell, category) for minutes; pagination by cursor.
**Trap:** treating it like Uber. It's read-heavy and static; no Redis GEO streaming needed. Say so.

## Instagram (photo feed)

**Shape:** [news feed](03-news-feed.md) + [large blobs](../06-patterns/06-large-blobs.md).
**Design:** presigned upload → S3 → async thumbnails/variants → CDN; posts metadata in Postgres (sharded by user); feed via hybrid fan-out into Redis; likes/comments counters via events.
**Deep dive:** media pipeline (variants per screen size, progressive JPEG/WebP, CDN keys), then fan-out.
**Trap:** forgetting that the bytes problem (PBs) and the feed problem are separate systems.

## Tinder (match + swipe)

**Shape:** [proximity](../06-patterns/08-proximity.md) + recommendation feed + [contention](../06-patterns/03-contention.md)-lite (mutual match).
**Design:** profiles in Postgres + geo index; a **deck** per user precomputed (candidates within radius × preferences × ranking) stored in Redis/Cassandra; swipes written to Cassandra `(swiper, swipee)`; on right-swipe check the reverse swipe (Redis set `likes:{swipee}` membership or a Bloom filter) → create match → notify.
**Deep dive:** avoiding re-showing profiles (seen set per user; Bloom filter when large) and the match check being cheap and consistent (one conditional write on a `(min_id, max_id)` match row).
**Trap:** computing candidates at swipe time; precompute decks, refresh periodically or on location change.

## Strava (activity upload + leaderboards)

**Shape:** [large blobs](../06-patterns/06-large-blobs.md) (GPS files) + [long-running tasks](../06-patterns/02-long-running-tasks.md) + [leaderboard](15-leaderboard.md).
**Design:** client records offline, uploads activity file via presigned URL → worker parses, computes stats, matches **segments** (geo index of segment start/end + polyline matching) → writes activity + segment efforts → updates segment leaderboards (Redis ZSET per segment) → feed fan-out to followers.
**Deep dive:** segment matching at scale (geohash candidates → map-matching) and leaderboard sharding by segment.
**Trap:** doing segment matching synchronously on upload.

## Robinhood (stock quotes + orders)

**Shape:** [real-time updates](../06-patterns/01-realtime-updates.md) (prices) + [payment-grade correctness](18-payment-system.md) (orders) + [contention](../06-patterns/03-contention.md).
**Design:** market data feed → Kafka by symbol → price cache → WebSocket/SSE fan-out by symbol (route viewers by symbol, batch updates ≤ 10/s per symbol); orders: idempotent `POST /orders` → order service (Postgres, ledger of cash/positions, buying-power check as a conditional update) → routed to exchange/broker → execution reports update order state via events.
**Deep dive:** the order lifecycle state machine with idempotent external calls and reconciliation (exactly like payments).
**Trap:** pushing every tick to every client; batch and coalesce.

## Online auction (eBay bidding)

**Shape:** [contention](../06-patterns/03-contention.md) + [real-time updates](../06-patterns/01-realtime-updates.md).
**Design:** bids `POST` with idempotency key → `UPDATE auctions SET high_bid=?, high_bidder=? WHERE id=? AND high_bid < ? AND ends_at > now()` (conditional write = correctness) → bid log appended → publish `auction:{id}` → SSE to watchers; auction close via a [scheduled job](17-job-scheduler.md) at `ends_at` (+ anti-sniping extension).
**Deep dive:** correctness of the max-bid update under a bid storm in the last 10 seconds (conditional write; or serialize per auction through a Kafka partition), and closing exactly once.
**Trap:** reading the current high bid, comparing in app code, then writing.

## Price tracking service (camelcamelcamel)

**Shape:** [web crawler](11-web-crawler.md)-lite + [long-running tasks](../06-patterns/02-long-running-tasks.md) + [notification system](10-notification-system.md).
**Design:** products table with `next_check_at` → scheduler enqueues checks (politeness per retailer domain, cached robots) → fetch/parse price → append to `price_history (product_id, ts, price)` (time-series store) → if price < any user's threshold (index on `(product_id, threshold)`) → notification pipeline.
**Deep dive:** scheduling frequency per product (popularity-adaptive) and the alert matching query at scale (millions of watches; range query on threshold).
**Trap:** checking all products at the same cadence; scraping without rate limits.

## News aggregator (Google News / Feedly)

**Shape:** [crawler](11-web-crawler.md) + dedup + ranking + [feed](03-news-feed.md).
**Design:** fetch RSS/pages on schedule → parse → **near-dup clustering** (SimHash/MinHash → story clusters) → NLP tags/topics → ranked per-topic lists (recency × source authority × engagement) precomputed in Redis → personalized feed = merge of followed topics; search via Elasticsearch.
**Deep dive:** clustering near-duplicate articles in a stream (fingerprint → candidate clusters → merge) and freshness-aware ranking.
**Trap:** per-user personalization computed on read for every article; precompute per topic, personalize the merge.

## Local delivery (DoorDash / Gopuff)

**Shape:** [Uber](06-uber.md) + inventory [contention](../06-patterns/03-contention.md) + [multi-step](../06-patterns/07-multi-step-processes.md).
**Design:** order saga (reserve inventory at the nearest DC → charge → dispatch) orchestrated by an order service; couriers stream location (Redis GEO); dispatch picks a courier by ETA (conditional assign); real-time status via SSE; ETA service.
**Deep dive:** inventory reservation per micro-warehouse (conditional decrement with TTL hold) + availability query "what can be delivered to me in 30 min" = nearby DCs with stock (cell → DC list, stock cache).
**Trap:** global inventory counts; it's per-location.

## Distributed cache (design Memcached/Redis Cluster)

**Shape:** [distributed KV](12-distributed-kv-store.md) minus durability + [consistent hashing](../01-fundamentals/07-consistent-hashing.md).
**Design:** client library hashes key → node (consistent hashing w/ vnodes, or fixed slots with a slot map in a config service); each node: in-memory hash table + LRU (or LFU) + TTL; optional replication per slot for availability; no persistence required.
**Deep dive:** eviction (LRU implementation: hash map + doubly linked list, O(1)), hot keys (client-side replication/local cache), cluster membership changes (slot migration, how clients learn: gossip or `MOVED` redirects like Redis Cluster), and thundering herd on node loss.
**Trap:** over-engineering consistency — it's a cache; say what's allowed to be lost.

## Online judge / LeetCode (code execution)

**Shape:** [long-running tasks](../06-patterns/02-long-running-tasks.md) + sandboxing + [leaderboard](15-leaderboard.md) for contests.
**Design:** `POST /submissions` → queue → runner pool executes in isolated containers/gVisor/Firecracker with CPU/memory/time limits, no network → compares outputs to test cases → result stored → status via polling/SSE; problems/tests in Postgres + object storage; contest leaderboard in Redis ZSET.
**Deep dive:** security isolation (seccomp, cgroups, read-only FS, per-run ephemeral sandbox) and the contest spike (100k submissions in minutes → autoscaled runners, priority for contest traffic, pre-warmed sandboxes).
**Trap:** running untrusted code in the API process or with network access.

## Metrics & monitoring (Datadog/Prometheus-like)

**Shape:** [ad click aggregator](13-ad-click-aggregator.md) + time-series storage + [real-time updates](../06-patterns/01-realtime-updates.md) for dashboards.
**Design:** agents push (or server pulls) metrics → Kafka → stream aggregation (per-10s rollups) → **TSDB** (Gorilla-style compression, time-partitioned, downsampling: 10s → 1m → 1h as data ages) → query service with caching → dashboards; alerting evaluates rules on the fresh rollups.
**Deep dive:** cardinality explosion (metric × tags = millions of series) — limit tags, index series IDs, pre-aggregate; and the storage/compression model.
**Trap:** one row per data point in a relational DB.

## ChatGPT-style LLM app (chat + history + streaming)

**Shape:** [real-time updates](../06-patterns/01-realtime-updates.md) (token streaming via SSE) + [long-running tasks](../06-patterns/02-long-running-tasks.md) + the LLM serving appendix in [ad clicks](13-ad-click-aggregator.md#appendix--the-2026-ai-variant-design-an-llm-inferenceserving-platform).
**Design:** conversations/messages in Postgres (sharded by user); request → gateway (auth, token-based rate limit) → router (model, priority) → inference pool with continuous batching → tokens streamed over SSE → persisted on completion; semantic cache for repeated prompts; RAG = embed → vector search → prompt assembly.
**Deep dive:** streaming reliability (client reconnect resumes from last token index; partial responses persisted) and GPU capacity management (queue depth, warm pool, fallback model).
**Trap:** treating inference like a stateless 50 ms API call.

## Hotel reservation (Booking.com)

**Shape:** [Ticketmaster](08-ticketmaster.md) with date-range inventory.
**Design:** `room_inventory (hotel_id, room_type, date, total, reserved)` → a booking for Jun 1–4 = one transaction that conditionally increments `reserved` for each night `WHERE reserved < total` (all-or-nothing); reservation row with status; payment saga; overbooking as a configurable `total × 1.1` if the business wants it.
**Deep dive:** the multi-row conditional update across the date range (and why it's single-shard: shard by `hotel_id`) and the search "available hotels in city for dates" (precomputed availability per (city, date) cache, refreshed from inventory events).
**Trap:** locking the whole hotel; lock only the (room_type, dates) rows, ordered to avoid deadlocks.

## Google Maps ETA / routing (sketch only)

**Shape:** mostly algorithmic (graph) + [real-time updates](../06-patterns/01-realtime-updates.md) (traffic).
**Design:** road graph partitioned geographically; preprocessing (contraction hierarchies) for fast shortest paths; live traffic from location streams aggregated per road segment every minute → edge weights; ETA = route cost with time-dependent weights; caching popular routes; map tiles via CDN.
**Deep dive:** keeping routing fast under changing weights (precompute static CH, apply live deltas at query time) and traffic aggregation pipeline.
**Trap:** Dijkstra on the whole graph per request.
