# Case Study 06 — Ride Hailing (Uber / Lyft) & Proximity Matching

**Why it's asked:** geospatial indexing under heavy writes (moving drivers), real-time matching with consistency (a driver can't get two rides), and location streaming. The proximity part generalizes to Yelp/"nearby friends"/DoorDash.

**Difficulty:** ★★★ · **Level:** L5 · **Time:** 45 min

**Patterns:** [proximity](../06-patterns/08-proximity.md) · [contention](../06-patterns/03-contention.md) · [real-time updates](../06-patterns/01-realtime-updates.md)

---

## 1. Requirements

**Functional**
- Riders request a ride from A to B; see nearby drivers and an ETA.
- Drivers stream location; get matched to a nearby rider; accept/decline.
- Track the ride live; defer payments, pricing surge (mention), ratings.

**Non-functional**
- Location updates: high write rate, low latency, can be lossy (last one wins).
- Matching: **a driver must be assigned to at most one ride** (consistency here), within a few seconds.
- Highly available; regional (a city is the natural partition).
- Scale: 10M drivers, 1M concurrently online; 100M rides/month.

**Hard parts:** the hot geo index for moving drivers; matching correctness under concurrency; location fan-out to the rider's app.

## 2. Estimates

- Location updates: 1M online drivers × every 4 s = **250k updates/s** (writes!). Each ~50 B → trivial bandwidth; the problem is write rate into an index.
- Ride requests: 100M/month → ~40/s avg, maybe 500/s peak in rush hour across cities — small.
- Nearby queries: each ride request ≈ a few geo queries → low. Riders idly watching the map adds more; cap refresh at every 5 s.

## 3. API

```
POST /v1/drivers/{id}/location   {lat, lng, heading, ts}      (over WebSocket/gRPC stream in practice)
GET  /v1/riders/nearby?lat&lng                                 → drivers[] (for the map)
POST /v1/rides                   {pickup, dropoff}             → {ride_id, status:MATCHING}
WS   ride updates                → {status, driver, eta, driver_location}
POST /v1/rides/{id}/accept       (driver)
```

## 4. Data model

```
drivers(id, status[OFFLINE|AVAILABLE|ON_TRIP], vehicle, rating)
rides(id, rider_id, driver_id, status, pickup, dropoff, created_at, ...)     -- Postgres, transactional
driver_locations: in-memory geo index (Redis GEO / custom), key = city/cell → {driver_id: (lat,lng,ts)}
location_history: Kafka → cold store (analytics, disputes)
```

## 5. High-level design

```mermaid
flowchart LR
    D[Driver app] -->|location every 4s| LG[Location gateway\nWebSocket/gRPC]
    LG --> LS[Location service]
    LS -->|GEOADD| GEO[(Geo index\nRedis GEO, sharded by city/cell)]
    LS -->|async| K[[Kafka: locations]] --> H[(History store)]
    R[Rider app] -->|request ride| API[Ride service] --> RDB[(Rides DB\nPostgres)]
    API --> M[Matching service]
    M -->|nearby drivers| GEO
    M -->|offer ride| D
    M -->|lock driver| RDB
    API -->|ride updates| R
    LS -->|driver position for active ride| R
```

## 6. Deep dive A — the geo index for moving drivers

Options: geohash in a DB (too slow at 250k writes/s and queries need neighbors), quadtree in memory (rebuild cost for moving points), **Redis GEO / cell-keyed sets** (fast, simple).

**Design:** key by coarse cell (geohash precision 4–5 ≈ 5–40 km, or H3 res 5–6) → `GEOADD cell:{id} lng lat driver_id`. Driver update: compute cell; if changed, `ZREM` old / `GEOADD` new; else just `GEOADD` (overwrite). Each Redis node handles ~100k+ ops/s → **~5–10 nodes** for 250k/s, sharded by cell → naturally spreads by geography. Dense city = hot shard → split that city into more cells.

Query "drivers within 3 km": `GEOSEARCH cell BYRADIUS` on the center cell + neighbor cells (if the radius crosses a boundary), merge, filter `AVAILABLE`, sort by *ETA* (call a routing service for the top 10, not straight-line distance).

Staleness: entries carry `ts`; ignore drivers not updated in 30 s (set TTL via a separate ZSET of last-seen, or lazy filter).

Memory: 1M drivers × ~100 B = 100 MB — tiny. The constraint is ops/s, not size. Say that.

## 7. Deep dive B — matching without double-booking

1. Rider requests → `rides` row `MATCHING`.
2. Matching service fetches candidates (nearest N available by ETA).
3. Offer to driver #1 with a 10 s timeout. On accept: **atomically** set `driver.status = ON_TRIP` iff it was `AVAILABLE` and `ride.driver_id = d` iff `ride.status = MATCHING`. Use a single Postgres transaction (both rows), or a conditional write / Redis `SET driver:{id}:lock ride_id NX PX 15000` as a short lease.
4. Loser of a race gets "ride already taken". Timeout → next candidate. Rider gives up after ~2 min.
5. Exactly one assignment is guaranteed by the conditional write, not by the matching service's good behavior — important: matching can be sharded/replicated freely.

Batching (Uber's actual approach): every ~2–5 s, collect all pending requests + available drivers in a region and solve an assignment problem (bipartite matching) to minimize total ETA, instead of greedy per-request. Mention as "if asked how to optimize."

## 8. Deep dive C — live tracking for the rider

Driver's location updates for an *active* ride are forwarded to the rider: Location service publishes `ride:{id}:loc` → rider's WebSocket gateway (see [chat](04-chat-whatsapp.md) for the gateway pattern). 1M active rides → 250k msgs/s through pub/sub — fine. Rider idle on the map (no ride) polls `nearby` every 5 s instead; don't push to millions of idle maps.

## 9. ETA & routing

A separate routing service (road graph, contraction hierarchies / precomputed, traffic-adjusted). Matching calls it for the top-K candidates only; cache ETAs per (cell, cell) for a minute.

## 10. Wrap-up

- Metrics: location update lag, geo-query p99, match time p50/p99, offer acceptance rate, double-assignment count (should be 0), WS fan-out lag.
- Degradation: routing service down → fall back to straight-line distance; geo index shard down → that city's matching degrades, not global; location updates can drop (last-write-wins) with no harm.
- Partition by city/region end-to-end (data locality, blast radius).
- Surge pricing: per-cell supply/demand ratio computed from the same geo index every minute.

## Deep-dive ladders (Bad → Good → Great)

**Driver location index**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Write every update to Postgres with lat/lng columns | 250k writes/s and bounding-box queries kill it |
| 🟨 Good | Redis GEO keyed by city/cell; neighbors on query; history async to Kafka | sub-ms queries, write rate spread across shards, nothing durable needed for current location |
| 🟩 Great | + freshness filtering, hot-city cell splitting, ETA-based ranking via routing service for top-K only, region-scoped everything | accurate matching with bounded cost and blast radius |

**Matching correctness**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Matching service picks a driver and sets fields in two separate writes | two riders can get the same driver |
| 🟨 Good | Conditional update on driver status + ride row in one transaction (or a short Redis lease confirmed in DB) | exactly one assignment regardless of how many matchers race |
| 🟩 Great | + offer/timeout loop, batch assignment per region every few seconds (bipartite matching), fallback to straight-line when routing is down | optimal and resilient |

## Common follow-ups

- *Yelp / static points?* Read-heavy → geohash column + index in Postgres (or quadtree in memory), cached per cell, replicated; see [geo fundamentals](../01-fundamentals/13-geospatial-indexing.md).
- *Why Redis GEO instead of a DB?* Write rate (250k/s) and sub-ms queries; durability isn't needed for current location.
- *Driver and rider in different cells at the boundary?* Query neighbors; cells are only an index, matching uses real ETA.
- *How does Uber do it?* H3 hex cells; a Ringpop/gossip-sharded in-memory service per city; batch matching.

## Level expectations

| Mid-level (L4) | Senior (L5) | Staff (L6) |
|---|---|---|
| Geo index + matching + ride DB; WebSocket for tracking | Cell-sharded Redis GEO with numbers; conditional assignment; offer/timeout; live tracking fan-out; routing service separation | Batch matching optimization, H3/S2 choice reasoning, surge from the same index, city-partitioned deployment, Uber's actual stack (Ringpop, H3) as references |
