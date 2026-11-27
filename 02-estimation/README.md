# Back-of-the-envelope estimation

Goal: in **2 minutes**, produce numbers that **change a design decision**. Nobody cares whether it's 8 TB or 12 TB; they care whether it's 10 GB (one box) or 10 PB (a storage system).

## Numbers to memorize

### Powers of 2 / sizes
| Power | ≈ | Name |
|---|---|---|
| 2^10 | 1 thousand | KB |
| 2^20 | 1 million | MB |
| 2^30 | 1 billion | GB |
| 2^40 | 1 trillion | TB |
| 2^50 | 1 quadrillion | PB |

### Time
- **1 day ≈ 86,400 s ≈ 10^5 s** (use 100k)
- **1 month ≈ 2.5 × 10^6 s**; **1 year ≈ 3 × 10^7 s**
- 1M requests/day ≈ **12 QPS**. 100M/day ≈ 1,200 QPS. 1B/day ≈ 12k QPS.
- Peak ≈ **2–3× average** (use 3× to be safe; 10× for bursty/event-driven systems)

### Latency (Jeff Dean's numbers, 2026-adjusted)
| Operation | Latency | Takeaway |
|---|---|---|
| L1 cache | 1 ns | |
| Main memory | 100 ns | |
| Redis / Memcached GET (same DC) | **0.2–1 ms** | cache is ~10× faster than DB |
| SSD random read | 100 µs | |
| Read 1 MB sequentially from SSD | 1 ms | |
| Round trip within datacenter | **0.5 ms** | |
| DB query (indexed, same DC) | **1–10 ms** | |
| Round trip US-West ↔ US-East | **~70 ms** | multi-region = tens of ms |
| Round trip US ↔ Europe | **~100–150 ms** | |
| HDD seek | 10 ms | avoid random HDD reads |

### Sizes (handy defaults)
| Thing | Size |
|---|---|
| UUID / ID | 16 B (or 8 B int64) |
| Timestamp | 8 B |
| Tweet-length text | ~300 B |
| Average web page (HTML) | ~100 KB |
| Thumbnail | ~10 KB |
| Photo (compressed, mobile) | ~300 KB–2 MB |
| 1 min of 1080p video | ~50–100 MB raw, ~20 MB after transcoding |
| DB row with a dozen columns | ~100 B–1 KB |

### Throughput ceilings (single node, rough)
| System | Rough ceiling |
|---|---|
| Postgres / MySQL, simple indexed reads | 5–20k QPS |
| Postgres / MySQL, writes | 1–5k QPS sustained |
| Redis | 100k+ ops/s |
| Kafka partition | 10s of MB/s; a broker many hundreds of MB/s |
| Cassandra node | 5–10k writes/s |
| Single WebSocket server | 100k–1M concurrent connections (memory-bound) |
| Nginx / L7 LB | 10s of k req/s per core |

Interviewers don't need these to be precise; they need you to know whether your design is 10× over or under a single node.

---

## The procedure (do it in this order, out loud)

```mermaid
flowchart LR
    A[DAU] --> B[Actions / user / day]
    B --> C[Requests / day]
    C -->|÷ 10^5| D[Average QPS]
    D -->|× 3| E[Peak QPS]
    E --> F{Which bottleneck?}
    F --> G[Storage / day → × 365 × 5 yrs]
    F --> H[Bandwidth = QPS × payload]
    F --> I[Memory for cache = hot set × item size]
    G & H & I --> J[DECISION: single box? cache? shard? CDN?]
```

Say the *decision*, not just the number.

---

## Worked example 1 — Twitter-like feed

**Given:** 300M DAU. Each user reads feed 10×/day, posts 0.5×/day. Tweet ≈ 300 B text; 10% have an image (~300 KB).

**QPS**
- Reads: 300M × 10 = 3B/day ÷ 10^5 = **30k QPS avg → ~100k peak**
- Writes: 300M × 0.5 = 150M/day ÷ 10^5 = **1.5k QPS avg → ~5k peak**
- Read:write = 20:1 → *decision:* optimize read path; precompute feeds; heavy caching.

**Storage**
- Text: 150M × 300 B = 45 GB/day → ~16 TB/yr → ~80 TB over 5 yrs. *Decision:* sharded DB, but not scary.
- Images: 15M × 300 KB = 4.5 TB/day → ~1.6 PB/yr. *Decision:* blob storage (S3-like) + CDN, never in the DB.

**Feed cache**
- Keep 500 latest post IDs per active user: 300M × 500 × 8 B = 1.2 TB. *Decision:* fits in a Redis cluster (~20–40 nodes), so fan-out-on-write into Redis lists is viable.

**Bandwidth**
- Image reads: say 100k peak feed loads/s × 5 images × 300 KB = 150 GB/s. *Decision:* CDN is mandatory; origin can't serve that.

---

## Worked example 2 — URL shortener

**Given:** 100M new URLs/month; read:write 100:1; keep 5 years.

- Writes: 100M / 2.5×10^6 s = **40 QPS** (tiny)
- Reads: **4k QPS avg**, ~12k peak → fits one well-indexed DB + a cache; cache the hot 20%.
- Storage: 100M × 12 × 5 = 6B rows × ~500 B = **3 TB**. One big DB or light sharding.
- Key space: 6B keys → base62, 62^7 ≈ 3.5 T ≥ 6B ✓ → **7-character keys**.
- *Decision:* the system is read-heavy and small — the interesting parts are key generation (collisions, predictability) and cache strategy, not scale.

---

## Worked example 3 — Video platform (YouTube-like)

**Given:** 5M uploads/day, avg 5 min; 1B views/day.

- Upload storage: 5M × 5 min × 20 MB/min (after transcode, all resolutions ~3×) = 5M × 300 MB = **1.5 PB/day** → ~500 PB/yr. *Decision:* this is a storage-and-CDN problem first; metadata DB is comparatively trivial.
- View QPS: 1B / 10^5 = 10k avg, 30k peak starting views; each streams ~ a few Mbps. 10M concurrent viewers × 3 Mbps = **30 Tbps**. *Decision:* CDN serves ~all bytes; origin only on cache miss; multi-tier CDN.
- Transcoding compute: 5M uploads/day × 5 min = 25M minutes/day of video; at ~1× realtime per core per resolution × 5 resolutions ≈ 125M core-minutes/day ≈ **90k cores continuously**. *Decision:* a big async job system with a DAG per video; this is a deep-dive candidate.

---

## Worked example 4 — Chat (WhatsApp-like)

**Given:** 1B DAU, 50 messages sent/user/day, avg 100 B.

- Messages: 50B/day → **500k msg/s avg, ~1.5M peak**. *Decision:* a write-optimized store (Cassandra/HBase-style, partitioned by chat_id), not a relational DB.
- Storage: 50B × 100 B = 5 TB/day (text only). With metadata ~×3. Retention policy matters — ask.
- Connections: assume 20% online concurrently = 200M WebSocket connections ÷ ~500k per server = **~400 chat servers** + a service that maps user → server. *Decision:* the presence/routing layer is a deep dive.

---

## Cheat phrases

- "Let me round: a day is 10^5 seconds."
- "Peak is 3× average, so ~X QPS. A single Postgres handles maybe 10k simple reads, so we need [cache / replicas / sharding]."
- "That's N TB — fits on one machine's disk but not in memory, so [index carefully / cache the hot set]."
- "At N GB/s of egress, origin can't serve this; CDN carries 95%+."
- "I'll skip the bandwidth estimate — it doesn't change the design here."  ← senior move: knowing what *not* to compute.
