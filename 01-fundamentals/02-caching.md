# Caching

**One line:** keep a copy of expensive-to-compute or expensive-to-fetch data somewhere faster/closer. A cache is a bet that the same data will be read again soon.

## Where caches live

```mermaid
flowchart LR
    B[Browser cache] --> CDN[CDN edge cache] --> LB[LB] --> App[App server\nlocal in-memory cache]
    App --> Dist[(Distributed cache\nRedis / Memcached)]
    Dist --> DB[(Database\nbuffer pool = its own cache)]
```

Each hop is ~10× slower than the previous. Say which layer you're adding and why.

## Read strategies

| Strategy | How | Pros | Cons |
|---|---|---|---|
| **Cache-aside** (lazy) | App checks cache; on miss reads DB and writes cache | Simple; only requested data is cached; cache failure ≠ outage | Miss penalty; stale after DB updates unless invalidated |
| **Read-through** | Cache itself loads from DB on miss | App code simpler | Cache library must know the DB; same staleness issue |

```mermaid
sequenceDiagram
    participant A as App
    participant C as Cache
    participant D as DB
    A->>C: GET user:42
    alt hit
        C-->>A: value
    else miss
        C-->>A: nil
        A->>D: SELECT ... WHERE id=42
        D-->>A: row
        A->>C: SET user:42 (TTL 10m)
    end
```

## Write strategies

| Strategy | How | Use when |
|---|---|---|
| **Write-around** | Write to DB; invalidate/skip cache. Cache fills on next read | Default with cache-aside. Write-heavy data that isn't re-read soon |
| **Write-through** | Write to cache *and* DB synchronously | Data read right after write; consistency between cache and DB matters |
| **Write-back / write-behind** | Write to cache; flush to DB async | Very high write rate (counters, likes); accept risk of loss on cache crash |

**The classic bug:** "update DB, then update cache" races with a concurrent read-miss → stale cache forever. Safer: **update DB, then *delete* cache key** (invalidate), accept a tiny window, and use a TTL as backstop.

## Eviction

- **LRU** (default), LFU (frequency-skewed workloads), FIFO, TTL-based.
- Redis: `allkeys-lru`, `volatile-ttl`, etc. Mention that you set a TTL on everything as a safety net.

## The problems interviewers will ask about

### Cache stampede / thundering herd
A hot key expires → thousands of requests miss simultaneously → DB dies.
Fixes: (1) **request coalescing / single-flight** — one request rebuilds, others wait; (2) **stale-while-revalidate** — serve stale, refresh in background; (3) **jittered TTLs** so keys don't expire together; (4) **early/probabilistic refresh** before expiry; (5) **lock** per key.

### Hot keys
One key (celebrity profile, flash-sale item) gets 1M reads/s → one cache shard melts.
Fixes: replicate the key to N shards with suffixes (`item:123:0..9`) and read from a random one; **local in-process cache** for the top-K hottest keys; request coalescing.

### Cache penetration
Requests for keys that don't exist (bad IDs, attackers) always miss → hit the DB.
Fixes: cache negative results (short TTL); **Bloom filter** of existing keys in front of the DB.

### Consistency
A cache is by definition eventually consistent with its source. Say so, and say which data in your system can tolerate it (feeds, profiles) and which can't (balances, inventory → read from DB or use write-through + short TTL).

## Redis vs Memcached (one-liner each)

- **Memcached:** multi-threaded, simple KV, strings only, great for a plain LRU cache.
- **Redis:** rich data structures (lists, sorted sets, sets, hashes, streams, HyperLogLog, geo), persistence, pub/sub, Lua scripts, cluster mode. Use when you need *structure* (leaderboards = sorted sets, feeds = lists, rate limits = INCR+EXPIRE).

## Sizing in one line

Cache the hot set: **80/20 rule → cache ~20% of daily working data**. Memory = items × avg size × 1.3 overhead. If that's > a few hundred GB, use a cluster (consistent hashing across nodes).

## In the interview, say

- "Cache-aside with Redis, TTL 5 min, invalidate on write. Hit rate target ~95%."
- "This key is hot — I'll replicate it across shards and add an in-process cache on the API servers."
- "To avoid a stampede when a hot key expires, I'll use single-flight so only one request rebuilds it."
- "I'm comfortable with eventual consistency here because [reason]; for [X] I'll read from the DB."
