# Case Study 20 — Post Search (Facebook/Twitter post search, keyword search over a firehose)

**Why it's asked:** Meta asks "design FB post search" to see whether you can build a search system from primitives (inverted index, posting lists) rather than saying "Elasticsearch". Tests indexing under a write firehose, ranking by recency/engagement, and the cost of a global index.

**Difficulty:** ★★★ · **Level:** L5 · **Time:** 45 min

**Patterns:** [scaling writes](../06-patterns/05-scaling-writes.md) · [scaling reads](../06-patterns/04-scaling-reads.md) · fundamentals: [search & inverted index](../01-fundamentals/12-search-and-inverted-index.md)

---

## 1. Requirements

**Functional**
- Users search posts by keyword(s); results sorted by **recency** or **engagement** (likes); paginated.
- New posts are searchable quickly (< ~1 min); edits/deletes reflected; privacy respected (only posts the searcher can see — simplify to public posts first, say you'd layer ACL filtering).

**Non-functional**
- Write firehose: 10k posts/s (1B/day); likes 100k/s (affects engagement sort).
- Query: 10k QPS, p99 < 500 ms.
- Availability over consistency (a minute of index lag is fine).
- Index size: years of posts — tens of TB of index → must shard.

**Hard parts:** keeping an inverted index fresh under 10k posts/s + 100k likes/s; sorting by engagement when likes change constantly; sharding the index and serving top-K across shards cheaply.

## 2. Estimates

- Posts: 1B/day × ~10 indexable terms → 10B postings/day ≈ (8 B doc id + 2 B tf) × 10B ≈ 100 GB/day of raw postings; ~36 TB/yr before compression (3–5× compressible). Needs ~50–100 shards for 1 year; more for all-time.
- Query fan-out: 10k QPS × 100 shards = 1M shard-queries/s → push-down top-K and aggressive caching of popular queries.

## 3. API

```
GET /v1/search?q=taylor+swift&sort=recent|top&cursor=&limit=20  → {posts:[{post_id, snippet, score}], next_cursor}
```

## 4. High-level design

```mermaid
flowchart LR
    P[Post service] -->|post created/edited/deleted| K[[Kafka: posts]]
    L[Like service] -->|like events| K2[[Kafka: likes]]
    K --> IDX[Indexers\ntokenize → postings]
    IDX --> SH[(Index shards\nterm → posting list\nsharded by term or by doc)]
    K2 --> ENG[Engagement aggregator\nper post like counts]
    ENG --> SH
    Q[Search API] --> CACHE[(Query cache\nquery → results)]
    Q --> AGG[Query coordinator\nscatter to shards, merge top-K]
    AGG --> SH
    Q --> HYD[Hydrate posts\nfrom post cache/DB]
```

## 5. Deep dive A — the index structure (don't just say "Elasticsearch")

- **Inverted index**: `term → posting list` of `(post_id, score hints)`. Two lists per term for the two sort orders:
  - **recent**: posting list sorted by `post_id` descending (Snowflake IDs are time-ordered) → "latest 20 posts with term X" is reading the head of the list; an AND query is a merge-intersection of lists walking from newest.
  - **top**: posting list sorted by engagement score; but likes change → keep top lists *capped* (e.g. top 10k posts per term by likes) and rebuild/update them from the engagement stream; the long tail isn't shown anyway.
- Storage: in-memory + SSD segments (Lucene-style immutable segments merged in the background), or a custom store: Redis sorted sets per term (`ZADD term:X post_id score`) is a legitimate interview answer at 10× smaller scale — say its memory cost.
- **Tokenization**: lowercase, strip punctuation, stem; stop words removed (or kept for phrase search); hashtags and mentions as separate terms; language-aware analyzers.
- **Deletes/edits**: tombstone set checked at query time + periodic rewrite; edits = delete + reindex.

## 6. Deep dive B — sharding the index

| Shard by | How queries work | Pros | Cons |
|---|---|---|---|
| **Term** | `hash(term)` → shard; a multi-term AND needs lists from several shards shipped to the coordinator | single-term queries hit one shard | hot terms (one shard owns "the", "love"); multi-term intersection moves big lists over the network |
| **Document** (post_id / time) | every shard has a full mini-index for its subset of posts; query fans out to all, each returns top-K, coordinator merges | balanced writes, intersection local, easy to add shards (new time ranges) | every query hits every shard (fan-out cost); mitigated by time-pruning for recency sort |
| **Hybrid: by time, then doc** | shards per day/week; "recent" queries touch the newest few shards first and stop when K is filled | recency is the common case | "top of all time" still fans out |

**Pick:** document/time sharding (what Twitter's Earlybird did) with early termination for recency. Replicate each shard 2–3× for read QPS. Keep the last ~week in memory-heavy "hot" shards; older on SSD "cold" shards queried only with explicit time ranges or for engagement sort.

## 7. Deep dive C — engagement sort under 100k likes/s

- Don't update the index per like. Aggregate likes per post in a stream job (per-minute counts) → update the engagement score for posts that crossed a threshold / changed rank materially → push to the shard's "top" lists in batches.
- Two-stage ranking: shard returns top-K by stored score; coordinator re-scores the merged candidates with fresh counts from a hot counter cache (Redis) before returning. Stale by a minute at worst.
- Viral posts: counters are hot keys → sharded counters; the top list only needs approximate ordering.

## 8. Query path & caching

- Normalize the query → cache key; cache results for popular queries 10–60 s (a large fraction of queries are head queries during events).
- Coordinator: scatter to shard replicas with a per-shard timeout; return partial results if a shard is slow (availability over completeness — say it).
- Pagination: cursor = (score, post_id) of the last result; each shard continues from it.
- Hydration: result IDs → post cache (MGET) → filter by privacy/ACL (post-filter; if filter rate is high, push an "is_public" flag into the index to pre-filter).

## 9. Wrap-up

- Metrics: indexing lag (post → searchable), query p99 by shard count, shard timeouts, cache hit rate, index size per shard, segment merge backlog.
- Degradation: skip cold shards under load; serve cached results; engagement sort falls back to recency if the counter cache is down.
- Capacity: add shards by time without resharding history; replicas for QPS.

## Common follow-ups

- *Why not Elasticsearch?* → it *is* this design (Lucene segments, doc sharding, scatter-gather); the interviewer wants you to explain its internals and its limits (refresh interval, hot shards, engagement updates). Say you'd use it and then describe the above.
- *Phrase search ("taylor swift" exactly)?* → positions in postings; intersect with position adjacency.
- *Typeahead?* → separate prefix structure ([autocomplete](14-search-autocomplete.md)).
- *Privacy filtering at scale?* → pre-filter flags in the index (public/friends-only) + post-filter for fine-grained ACLs; for friends-only search, restrict to the searcher's friends' posts (small set → different, pull-style query).

## Level expectations

| Mid-level | Senior | Staff |
|---|---|---|
| Kafka → Elasticsearch; search API; cache | Builds the inverted index from primitives, two sort orders, time/doc sharding with early termination, batched engagement updates, scatter-gather with partial results | Memory/SSD tiering, index compression, hot term handling, privacy pre/post filtering, how Earlybird/Unicorn (Twitter/Meta) differ, cost per QPS |
