# Case Study 11 — Web Crawler

**Why it's asked:** Google's favorite. It's a distributed pipeline with a huge, deduplicated frontier; it tests politeness (rate limiting per host), prioritization, dedup at scale (URL and content), fault tolerance, and the honesty to say what's hard (traps, freshness).

**Difficulty:** ★★★ · **Level:** L5 · **Time:** 45 min

**Patterns:** [long-running tasks](../06-patterns/02-long-running-tasks.md) · [scaling writes](../06-patterns/05-scaling-writes.md)

---

## 1. Requirements

**Functional**
- Start from seed URLs; download pages; extract links; keep crawling. Store page content for indexing.
- Re-crawl pages for freshness (priority by importance/change rate).
- Respect `robots.txt`; configurable scope (whole web vs a domain).

**Non-functional**
- **Scale**: ~1B pages/month (say 10B URLs known); ~400 pages/s avg, bursts higher.
- **Politeness**: never overload a host (≤ 1 req/s per domain, honor crawl-delay).
- **Robustness**: malformed HTML, infinite URL spaces (traps), slow hosts, duplicates.
- Extensible (later: images, JS rendering), and restartable without losing the frontier.

**Hard parts:** the URL frontier (prioritization + politeness), dedup of 10B URLs and of content, and traps.

## 2. Estimates

- 1B pages/month ≈ **400 pages/s**; avg page 100 KB (HTML) → 40 MB/s download → ~100 TB/month stored (compressed ~1/5).
- URL set: 10B × ~100 B = 1 TB of URLs — doesn't fit in one machine's RAM → Bloom filter (10B × 10 bits ≈ 12 GB) in memory + sharded KV on disk for exact checks.
- Fetchers: each handles ~50–100 concurrent connections, limited by DNS and host politeness, not CPU → a few hundred workers.

## 3. High-level design

```mermaid
flowchart LR
    SEED[Seed URLs] --> F[URL frontier\nprioritizer + politeness queues]
    F --> W[Fetcher workers\nDNS cache, robots cache]
    W -->|HTML| CS[(Content store\nblob, compressed)]
    W --> P[Parser / extractor\nlinks, text]
    P --> CD[Content dedup\nsimhash / hash]
    P --> UF[URL filter + normalizer\nscope, robots, blocklist]
    UF --> UD[URL dedup\nBloom + KV]
    UD --> F
    W --> MD[(Crawl metadata\nurl, last_fetch, status, hash)]
    CS --> IDX[Downstream: indexer]
    DNS[(DNS resolver cache)] -.-> W
```

## 4. Deep dive A — the URL frontier (the heart)

Two concerns pull in opposite directions: **priority** (important pages first) and **politeness** (one host at a time, with delays). Mercator-style two-stage design:

```mermaid
flowchart LR
    IN[New / re-crawl URLs] --> PR[Prioritizer\nscore: PageRank, depth,\nchange rate, freshness need]
    PR --> FQ1[Front queue p=1] & FQ2[Front queue p=2] & FQn[... p=n]
    FQ1 & FQ2 & FQn -->|biased random pick| SEL[Selector]
    SEL -->|route by host| BQ1[Back queue host A] & BQ2[Back queue host B] & BQm[... one per host]
    BQ1 & BQ2 & BQm --> HEAP[Min-heap of hosts\nby next-allowed-time]
    HEAP --> W[Fetchers pop\nthe host that is ready]
```

- **Front queues** by priority; selector picks higher-priority queues more often.
- **Back queues**: exactly one per host; a heap keyed by `next_allowed_fetch_time` enforces delay per host (robots crawl-delay or default 1 s). A fetcher takes the earliest-ready host, fetches one URL, reschedules the host at `now + delay`.
- Storage: the frontier is huge → mostly on disk (Kafka topics / RocksDB / a queue service), with the heads in memory. Checkpoint for restart.
- Distributed: partition hosts across frontier shards by `hash(host)` so politeness for a host is enforced in one place. Fetchers are stateless and pull from their shard.
- Re-crawl: completed URLs re-enter with a priority derived from observed change frequency (news sites hourly, static pages monthly) — adaptive.

## 5. Deep dive B — dedup

- **URL dedup**: normalize (lowercase host, strip fragments, sort query params, resolve relative, remove default ports/session IDs) → check **Bloom filter** (in memory, ~12 GB for 10B at 1% FP; false positives mean *occasionally skipping* a new URL — acceptable) → on "maybe seen", confirm in a sharded KV (RocksDB/Cassandra). Shard by `hash(url)`.
- **Content dedup**: exact (SHA-256 of body) catches mirrors; near-duplicate via **SimHash/MinHash** (64-bit fingerprint, Hamming distance ≤ 3 = near-dup) — index fingerprints in a permuted-table structure for fast lookup. Skip storing/reindexing near-dups; still extract links.

## 6. Deep dive C — robustness

- **Traps**: calendars with infinite "next month", session IDs, deep paths. Mitigate: max depth, max URLs per host per crawl cycle, URL length limit, pattern blocklists, prefer pages with inbound links from elsewhere.
- **robots.txt**: fetch once per host, cache 24 h; honor disallow + crawl-delay; identify with a UA; sitemap hints for discovery.
- **DNS**: resolver cache (DNS can be the bottleneck at 400 fetches/s across many hosts); async resolution.
- **Timeouts** per request (connect 5 s, total 30 s); size cap (skip > 10 MB); content-type filter (HTML only unless configured).
- **Failure**: fetcher dies → its in-flight URLs are leased with a timeout and get re-queued; frontier checkpointed; idempotent processing (writing the same page twice is harmless).
- **JS-rendered pages**: separate headless-browser fetcher pool for a prioritized subset (10× the cost).

## 7. Storage

- Raw HTML in blob storage (compressed, keyed by URL hash + fetch time); metadata (URL, status, fetch time, content hash, outlinks count) in a wide-column store keyed by URL hash (Bigtable-style — this is literally what Google's webtable was).
- Downstream: indexer consumes new/changed pages via a Kafka topic of "page fetched" events.

## 8. Wrap-up

- Metrics: pages/s, frontier size, per-host delay violations (must be 0), fetch error rate by type, dedup ratio, freshness (age distribution of important pages), DNS latency.
- Degradation: blob store slow → buffer locally briefly then back off fetchers (don't drop pages); a host blocks us → mark and back off exponentially.
- Scaling knob: frontier shards (by host) and fetcher count; politeness means more hosts in parallel, not more per host.

## Deep-dive ladders (Bad → Good → Great)

**The frontier**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | One FIFO queue of URLs | no priority; hammers one host; traps consume everything |
| 🟨 Good | Priority queues + per-host queues with a delay heap (Mercator) | polite and prioritized |
| 🟩 Great | + host-sharded frontier, adaptive re-crawl by change rate, lease-based fetch with checkpointing, trap heuristics | scales, restarts safely, stays fresh |

**Dedup**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Check a DB for every URL | 10B lookups; slow |
| 🟨 Good | Bloom filter in memory + KV confirm | fast, memory-bounded, tunable FP |
| 🟩 Great | + URL normalization, SimHash near-dup content detection, per-shard filters | fewer wasted fetches and index pollution |

## Common follow-ups

- *Priority function?* Inbound link count/PageRank, site authority, historical change rate, user query demand, depth from seed.
- *Freshness vs coverage?* Separate budgets: X% of fetches for re-crawl of known-important pages, Y% for discovery.
- *Distributed BFS vs DFS?* BFS-ish by priority; depth-limited to avoid traps.
- *How does the indexer use this?* [Search & inverted index](../01-fundamentals/12-search-and-inverted-index.md).

## Level expectations

| Mid-level (L4) | Senior (L5) | Staff (L6) |
|---|---|---|
| Queue + fetchers + storage + dedup set | Front/back queues with politeness heap, Bloom + KV dedup, SimHash, robots/DNS caching, traps, lease-based fault tolerance, numbers | Priority function design, freshness vs coverage budgets, JS rendering pool economics, webtable storage model, distributed BFS/depth policies |
