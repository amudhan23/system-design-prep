# Geospatial Indexing

**One line:** "find things near me" needs an index that turns 2-D location into something a database can range-scan. The three answers are **geohash**, **quadtree**, and **H3/S2 cells**; at interview level they're interchangeable, and you should be able to explain one properly.

## Why naive doesn't work

`SELECT * FROM drivers WHERE lat BETWEEN ? AND ? AND lng BETWEEN ? AND ?` with B-tree indexes on `lat` and `lng` uses only one index well → scans a whole latitude band. Need an index on *both* dimensions at once.

## Geohash

Interleave the bits of latitude and longitude, base-32 encode. Longer string = smaller cell. **Shared prefix ≈ nearby** (mostly).

```mermaid
flowchart TB
    W["World"] --> A["9"] & B["d"] & C["..."]
    A --> A1["9q"] & A2["9r"]
    A1 --> A11["9q8"] & A12["9q9"]
    A12 --> X["9q9p ... (≈ 20 km)"] --> Y["9q9p3 ... (≈ 5 km)"] --> Z["9q9p3h (≈ 1 km)"]
```

| Precision | Cell size |
|---|---|
| 4 | ~40 km |
| 5 | ~5 km |
| 6 | ~1.2 km |
| 7 | ~150 m |
| 8 | ~40 m |

**Query "within 2 km":** compute geohash at precision 5 for the center, fetch that cell **and its 8 neighbors** (edge problem: a point 10 m away can be in a different cell), then filter by true distance. Store as a string column with a B-tree index, or in Redis (`GEOADD` uses this internally) — prefix queries are range scans.

## Quadtree

Recursively split the map into 4 quadrants until each leaf has ≤ k points. Adaptive: dense cities get deep subtrees, oceans stay shallow. Great in-memory structure (fits: 500M points ≈ tens of GB) for a static-ish dataset (restaurants, POIs). Dynamic data (moving drivers) → rebuild cost; prefer geohash/H3 in a KV store.

## H3 (Uber) / S2 (Google)

Hexagonal (H3) or spherical-square (S2) hierarchical cells with stable IDs and good neighbor properties. Say "H3 cells at resolution 8 (~0.7 km²)" and interviewers nod. Same usage pattern: key = cell_id, query = cell + ring of neighbors.

## The two classic shapes

### Static points (Yelp, "restaurants near me")
- Data rarely changes; **read-heavy**.
- Precompute geohash/cell per business; index `(geohash_prefix)`; cache cell → list of business IDs in Redis; replicate heavily.

### Moving points (Uber drivers, friends' locations)
- **Write-heavy**: 1M drivers × every 4 s = 250k location updates/s.
- Keep *current* location in memory: Redis `GEOADD drivers:<cell>` or a map `cell_id → set(driver_id)`; driver moves between cells → remove from old, add to new. Shard by cell/region.
- Persist history async (Kafka → cold store) for analytics, not for matching.
- Query: cell + neighbors, filter by ETA not just distance.

## In the interview, say

- "Index locations by geohash (precision 6 ≈ 1 km). 'Nearby' = the center cell plus 8 neighbors, then filter by real distance."
- "Driver locations are hot, in-memory: Redis GEO keyed by region; updates every 4 s go to Redis and async to Kafka for history."
- "Businesses are static → quadtree in memory or precomputed geohash lists, cached and replicated — it's read-heavy."
- "At the edges of cells I include neighbors so I don't miss something 10 m away across a boundary."
