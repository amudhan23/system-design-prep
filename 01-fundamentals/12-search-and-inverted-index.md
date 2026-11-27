# Search & the Inverted Index

**One line:** to find documents containing a word, don't scan documents — keep a map from each word to the list of documents containing it. That map is an inverted index; Elasticsearch/Lucene is a sharded, replicated inverted index with ranking.

```mermaid
flowchart LR
    subgraph docs [Documents]
        d1["doc 1: 'cheap red shoes'"]
        d2["doc 2: 'red running shoes'"]
        d3["doc 3: 'cheap laptop'"]
    end
    subgraph idx [Inverted index]
        t1["cheap → [1, 3]"]
        t2["red → [1, 2]"]
        t3["shoes → [1, 2]"]
        t4["running → [2]"]
        t5["laptop → [3]"]
    end
    docs -->|tokenize, lowercase,\nstem, stop-words| idx
    q["query: red shoes"] --> idx
    idx -->|intersect red ∩ shoes = 1,2\nthen rank| res["results: 2, 1"]
```

## Pipeline

1. **Analysis**: tokenize → lowercase → remove stop words → stem ("running" → "run") → optional synonyms, n-grams (for autocomplete / fuzzy).
2. **Index**: term → **postings list** (doc IDs, positions, term frequency). Sorted doc IDs → fast intersection. Skip lists / block compression.
3. **Query**: analyze the query the same way; AND = intersect postings, OR = union; phrase queries use positions.
4. **Rank**: TF-IDF / **BM25** (term frequency × rarity, length-normalized) + business signals (recency, popularity, personalization). Modern: a second-stage ML re-ranker, or vector similarity for semantic search.

## Elasticsearch mental model

- Index → N **shards** (each a Lucene index) × replicas. Docs routed to a shard by `hash(_id)`.
- Query goes to **every shard** (scatter), each returns top-k, coordinator merges (gather). That's why you keep shard count sane and use routing keys when you can (e.g. route by `tenant_id` → query hits one shard).
- **Near-real-time**: new docs visible after a refresh (~1 s). Segments are immutable; merges in the background (LSM-like).
- Never the source of truth. Fed from the primary DB via CDC / events; rebuildable.

## Keeping the index in sync

```mermaid
flowchart LR
    DB[(Primary DB)] -->|CDC / outbox events| K[[Kafka]] --> IX[Indexer] --> ES[(Elasticsearch)]
```
Eventually consistent (seconds). If a product must be searchable *immediately* after creation, write to ES synchronously too (dual write) and accept the complexity, or just tell the user "indexing".

## Autocomplete / typeahead (different structure)

- **Trie** (prefix tree) with top-k completions cached at each node, or
- ES `completion` suggester / edge n-grams, or
- Precomputed `prefix → top 10` in Redis, rebuilt from query logs every few minutes. (See [case study 14](../03-case-studies/14-search-autocomplete.md).)

## Semantic / vector search (2026 interviews ask)

- Embed docs and queries with a model → vectors; find nearest neighbors with **ANN** index (HNSW, IVF). Stores: pgvector, Pinecone, Milvus, ES/OpenSearch kNN, Vespa.
- Usually **hybrid**: BM25 candidates ∪ vector candidates → re-rank. Say that keyword search still wins on exact matches / IDs / rare terms.

## In the interview, say

- "Search is a separate Elasticsearch cluster fed by CDC from Postgres; eventually consistent within a few seconds; rebuildable from the DB."
- "I'll route by `tenant_id` so a tenant's search hits one shard instead of scatter-gathering 50."
- "Ranking: BM25 for relevance, boosted by recency and popularity; later an ML re-ranker on the top 100."
- "Typeahead is a different problem — precomputed prefix → top-k in Redis, not a full-text query per keystroke."
