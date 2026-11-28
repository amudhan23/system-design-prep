# Pattern 8 — Proximity-Based Services

**Recognize it:** "near me": drivers, restaurants, stores, friends, delivery couriers, events, listings. Two sub-shapes with different answers: **static points, read-heavy** (Yelp) vs **moving points, write-heavy** (Uber).

## The ladder

```mermaid
flowchart LR
    A["Bad: WHERE lat BETWEEN … AND lng BETWEEN …<br/>with separate B-tree indexes<br/>(scans a whole latitude band)"] --> B["Good: a real geo index<br/>PostGIS GiST / Elasticsearch geo /<br/>Redis GEO"]
    B --> C["Great: cell-based partitioning<br/>(geohash / H3 / S2) with<br/>neighbor lookup, sharded by region,<br/>in-memory for moving objects"]
```

| Rung | Pick when | Notes |
|---|---|---|
| **Plain SQL bounding box** | < ~100k points, low QPS, prototype | honest answer: "at this scale a bounding box with a composite index is fine" |
| **PostGIS (GiST / R-tree)** | static points, rich queries (polygons, distance sort), millions of rows, moderate QPS | one database, strong consistency, no new infra; add replicas for reads |
| **Elasticsearch geo** | you already need text search + geo filters (restaurants by cuisine near me) | eventually consistent via CDC |
| **Redis GEO** | moving objects, 100k+ updates/s, sub-ms radius queries, durability not required | key per region/cell; `GEOADD`/`GEOSEARCH`; memory is tiny (100 B/point) — the constraint is ops/s |
| **Cell index (geohash/H3/S2) + KV** | planet scale; shard by cell; precompute per-cell lists | query = center cell + ring of neighbors, then filter by true distance/ETA |

## Static vs moving

| | Static (Yelp, listings) | Moving (Uber, friends map) |
|---|---|---|
| Write rate | low (daily updates) | huge (every 3–5 s per object) |
| Store | PostGIS / ES / precomputed cell → IDs in Redis, replicated | Redis GEO or in-memory service, sharded by city/cell; history async to Kafka |
| Query | cell + neighbors, cached per cell for minutes | cell + neighbors, filtered by freshness (ignore stale > 30 s) and status |
| Consistency | eventual is fine | last-write-wins per object |
| Deep dive | caching by cell, ranking (distance × rating), pagination | hot city shards, update fan-in, matching correctness ([contention](03-contention.md)) |

## The probes

- *Point 10 m away but across a cell boundary?* → always include the 8 neighbors (or the H3 k-ring), then filter by real distance.
- *Cell size?* → geohash precision 5–6 (≈ 5 km / 1 km) for cities; adapt: dense areas → smaller cells. Say the tradeoff: smaller cells = more neighbor lookups, bigger = more filtering.
- *Why not quadtree?* → excellent in-memory structure for static data (adaptive density); rebuild cost makes it worse for moving points.
- *Distance vs ETA?* → straight-line for candidate selection, routing-service ETA for the top-K.
- *Scale by city* → region is the natural partition for everything: index shards, matching, caches, blast radius.

## Used in

[Uber](../03-case-studies/06-uber.md) · [Yelp sketch](../03-case-studies/21-quick-sketches.md) · [Local delivery sketch](../03-case-studies/21-quick-sketches.md) · [Tinder sketch](../03-case-studies/21-quick-sketches.md) · fundamentals: [geospatial indexing](../01-fundamentals/13-geospatial-indexing.md)
