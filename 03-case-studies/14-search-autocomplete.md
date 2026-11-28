# Case Study 14 — Search Autocomplete / Typeahead

**Why it's asked:** a focused problem with a clear data-structure core (trie / prefix tables), extremely tight latency, heavy read skew, and an offline/online split. Great for checking whether you can keep a design *simple*.

**Difficulty:** ★★☆ · **Level:** L4–L5 · **Time:** 35–45 min

**Patterns:** [scaling reads](../06-patterns/04-scaling-reads.md)

---

## 1. Requirements

**Functional**
- As the user types, return the top-5/10 most popular completions for the prefix.
- Popularity from historical search frequency, refreshed regularly (hourly–daily; "trending" can be a follow-up).
- Prefix only (no fuzzy/typo tolerance initially); lowercase, ASCII/Unicode; filter offensive terms.

**Non-functional**
- **Latency < 100 ms end-to-end** (feels instant); results per keystroke.
- Extremely read-heavy: 10× the search QPS (every keystroke). Say 100k–1M QPS peak.
- Highly available; stale by an hour is fine (eventual).
- Scale: ~1B unique queries in the corpus.

**Hard parts:** serving top-K for any prefix in ~ms at huge QPS; building/refreshing the data cheaply; distributing the structure.

## 2. API

```
GET /v1/suggest?q=<prefix>&limit=5    → {suggestions: ["...", ...]}
```
Client: debounce (~50–100 ms), cancel in-flight requests, cache responses per prefix locally, send only after 2+ chars.

## 3. The core structure

```mermaid
flowchart TB
    root((root)) --> b((b))
    b --> be((be))
    be --> bee((bee))
    be --> bes((bes))
    bes --> best((best))
    bee --> beer["beer  (freq 900)"]
    bee --> been["been  (freq 300)"]
    best --> bestb["best buy (freq 2500)"]
    best --> bestf["best friend (freq 1200)"]
    be -. "cached top-3 at node: [best buy, best friend, beer]" .-> be
```

**Trie with top-K cached at every node.** A lookup = walk the prefix (O(len)) and return the node's precomputed list; no subtree traversal at query time. Memory: a node stores top-K (K=10) query IDs/strings → with 1B queries the trie is tens of GB → shard it.

Alternative that's simpler to operate: **precomputed `prefix → top-K` table** in Redis/Cassandra (keys: every prefix of every query up to length ~20). 1B queries × ~10 prefixes = 10B keys — big but flat; sharded KV handles it; no custom in-memory service. Many real systems do exactly this. Pick one and defend it; mention the other.

## 4. High-level design

```mermaid
flowchart LR
    U[User typing] -->|GET /suggest| CDN[CDN / edge cache\nshort TTL per prefix]
    CDN --> LB[LB] --> S[Suggest service\nin-memory trie shard or KV lookup]
    S --> R[(Prefix → top-K store\nRedis / Cassandra, sharded by prefix)]
    L[Search logs] --> K[[Kafka]] --> AGG[Aggregator\nhourly/daily counts per query]
    AGG --> BUILD[Builder\ntop-K per prefix, offensive filter]
    BUILD -->|bulk load new version| R
    BUILD --> SNAP[(Trie snapshots\nblob)] -.-> S
```

Two planes:
- **Online**: read-only lookup; cacheable by prefix (CDN with 1–5 min TTL catches the head: popular prefixes are a tiny set).
- **Offline**: logs → counts → rebuild top-K per prefix → swap in a new version atomically (versioned keys or blue/green trie snapshot).

## 5. Deep dive A — building & refreshing

- Count queries per time window from logs (Kafka → Flink/Spark). Weight recent windows higher (exponential decay) so trends surface; for strict "trending", add a short-window pipeline (last 10 min) that overrides/merges.
- Build: for each query, update top-K for each of its prefixes — straightforward map-reduce keyed by prefix; output ~10B (prefix, top-K) rows → bulk-load to the KV store as a new version (e.g. key `v2:<prefix>`; flip a pointer; delete `v1` later). For a trie service: build a snapshot file, ship to serving nodes, hot-swap.
- Frequency: hourly rebuild of the head; daily for the full set. Incremental updates (bump counts, re-sort top-K lists) are possible but the batch rebuild is simpler and the interviewer will accept "hourly" for most products.
- Filtering: offensive/blocked terms removed at build; personalization/locale handled by building per-locale tables (`en-US:<prefix>`).

## 6. Deep dive B — serving at 1M QPS under 100 ms

- Per-request: one KV `GET` (~0.5 ms) or one in-memory trie walk (µs). The latency budget is dominated by network; put serving nodes in every region; CDN/edge cache hot prefixes.
- Sharding the trie: by first 1–2 characters is uneven (`s` vs `x`) → shard by *ranges* of prefixes sized by traffic (a lookup table: `a–ap → shard 1`, …), or just use the KV approach with hash sharding (no hot shard issue since prefix keys hash evenly and the hottest prefixes are CDN-cached anyway).
- Replicas: trie shards are read-only → replicate freely; LB round-robin. KV store: Redis Cluster with replicas.
- Memory sizing (trie): limit stored queries to those with count ≥ threshold (the long tail is never suggested) → trie shrinks 10–100×.

## 7. Nice-to-haves (say them, don't build them)

- Typo tolerance: edit-distance expansion of the prefix (limited to 1 edit, for ≥ 4 chars) or a separate fuzzy index; costs 10× lookups.
- Personalization: client-side merge of the user's own recent searches with global suggestions (cheap, private).
- Multi-word: suggestions are full queries, not words; prefix matching on the whole query string; optionally also index from word boundaries ("buy" → "best buy").

## 8. Wrap-up

- Metrics: p99 latency, QPS, CDN/edge hit rate, suggestion CTR (quality), build pipeline freshness (age of serving data), store memory.
- Degradation: store down → serve from edge cache / an older snapshot; empty results are acceptable (search still works).
- Blue/green data versions make rollback trivial if a bad build ships.

## Deep-dive ladders (Bad → Good → Great)

**Serving top-K per prefix**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Full-text query on every keystroke | 100 ms × 1M QPS; not viable |
| 🟨 Good | Trie with top-K cached per node, or precomputed prefix → top-K in a KV | O(prefix) lookup; read-only online path |
| 🟩 Great | + offline rebuild pipeline with decay, blue/green data versions, edge caching of hot prefixes, locale tables, streaming trending overlay | fresh, cheap, rollback-safe |

## Common follow-ups

- *Why not Elasticsearch completion suggester?* It works at modest scale; at 1M QPS a precomputed KV is cheaper and more predictable.
- *How do you handle a brand-new trending term?* Short-window streaming pipeline merges into the top-K every minute for the head of the distribution.
- *What's the write path?* There's no online write — users never write; logs feed the batch. That's the key simplification.

## Level expectations

| Mid-level (L4) | Senior (L5) | Staff (L6) |
|---|---|---|
| Trie; return top suggestions | Precompute/online split, KV vs trie decision with sizing, build pipeline, caching layers, versioned swaps, client debounce | Trending overlay pipeline, typo tolerance costs, personalization placement, sharding by traffic ranges |
