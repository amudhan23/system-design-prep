# Case Study 05 — Video Platform (YouTube / Netflix)

**Why it's asked:** media systems test blob storage, CDN, async processing pipelines (transcoding DAG), and the gap between a tiny metadata problem and a gigantic bytes problem. Deep dives: **upload/transcoding pipeline** and **streaming/CDN**.

**Difficulty:** ★★☆ · **Level:** L5 · **Time:** 45 min

**Patterns:** [large blobs](../06-patterns/06-large-blobs.md) · [long-running tasks](../06-patterns/02-long-running-tasks.md) · [scaling reads](../06-patterns/04-scaling-reads.md)

---

## 1. Requirements

**Functional**
- Upload a video; it becomes watchable (in multiple resolutions) within minutes.
- Watch: smooth playback with adaptive quality; seek.
- Metadata: title, description, view count; basic search (defer ranking/recommendations/comments).

**Non-functional**
- Upload reliability for large files (GBs) over flaky mobile networks (resumable).
- Playback start < 1–2 s; no buffering under normal bandwidth.
- Highly available for playback; uploads can degrade.
- Scale: 1B views/day, 5M uploads/day. Cost matters: storage + egress dominate.

**Hard parts:** the transcoding pipeline (compute, reliability, parallelism) and serving petabytes via CDN cheaply.

## 2. Estimates

- Uploads: 5M/day × 5 min avg × ~300 MB (all renditions) = **1.5 PB/day** of storage growth.
- Transcode compute: ~25M video-minutes/day × ~5 renditions ≈ 125M core-min/day ≈ **~90k cores** steady → a serious job system; GPU encoders change the math but not the design.
- Views: 1B/day → 12k starts/s avg, 30k+ peak. Concurrent viewers ~10M × 3 Mbps = **30 Tbps** → CDN mandatory; origin serves only misses.
- Metadata: 5M rows/day, trivial for a relational DB.

## 3. API

```
POST /v1/videos                       {title, description, size, mime}   → {video_id, upload_url (pre-signed, multipart)}
POST /v1/videos/{id}/complete         (client finished upload)
GET  /v1/videos/{id}                  → {metadata, status, manifest_url}
GET  <cdn>/videos/{id}/master.m3u8    → HLS manifest → segment URLs
POST /v1/videos/{id}/view             (analytics, async)
```

## 4. Data model

```
videos(id, uploader_id, title, desc, status[UPLOADING|PROCESSING|READY|FAILED], duration, created_at)
renditions(video_id, resolution, codec, bitrate, manifest_path)
raw object:    s3://raw/{video_id}/original
segments:      s3://cdn-origin/{video_id}/{rendition}/seg_{n}.ts  +  playlist.m3u8
view_counts:   Redis counter → periodic flush → DB; analytics events → Kafka → warehouse
```

## 5. High-level design

```mermaid
flowchart LR
    U[Uploader] -->|1 create| API[API] --> DB[(Metadata DB)]
    U -->|2 multipart PUT| RAW[(Raw blob storage)]
    RAW -->|3 object-created event| Q[[Job queue]]
    Q --> ORCH[Transcode orchestrator\nDAG per video]
    ORCH --> W1[Split into chunks]
    W1 --> W2[Transcode chunk\n× resolutions, parallel]
    W2 --> W3[Package HLS/DASH\n+ thumbnails]
    W3 --> OUT[(Origin blob storage)]
    W3 -->|status READY| DB
    V[Viewer] -->|GET metadata| API
    V -->|manifest + segments| CDN[CDN] --> OUT
    V -.->|view events| K[[Kafka]] --> AN[(Analytics)]
```

## 6. Deep dive A — upload & transcoding pipeline

**Upload:** pre-signed multipart (5–100 MB parts), parallel, resumable (client asks which parts are done). Row is `UPLOADING` until `complete`. Virus/format sniff on complete.

**Transcoding as a DAG** (split → encode chunks in parallel → stitch/package → thumbnails → done):
- Split the original into **GOP-aligned chunks** (e.g. 10 s) so each chunk encodes independently; this turns a 2-hour serial encode into hundreds of parallel 10 s jobs → minutes instead of hours.
- Each chunk job: `(video_id, chunk_n, resolution)` → encoded chunk in blob storage. Stateless workers, autoscaled on queue depth; spot/preemptible instances are fine because jobs are idempotent and retryable.
- Orchestrator (Temporal / Step Functions / a DB-backed state machine) tracks per-video progress; retries failed chunks; marks `READY` when all renditions are packaged. Priority queues: short videos / popular creators first.
- Idempotency: output path is deterministic from `(video_id, chunk, rendition)`; re-running overwrites identically.
- Progressive availability: publish 360p as soon as it's done; higher renditions later.
- Failure: poison videos (corrupt files) → DLQ after N tries, status `FAILED`, user notified.

## 7. Deep dive B — streaming & CDN

- **Adaptive bitrate (HLS/DASH)**: each rendition is a playlist of 2–6 s segments; master manifest lists renditions; player measures throughput and picks per segment. Seeking = jump to the segment containing the timestamp.
- **CDN**: segments are immutable → cache forever at edge. Popular videos: > 99% hit; long tail: origin shield collapses misses. Multi-tier (edge → regional → origin). Netflix goes further with Open Connect appliances *inside* ISPs and pre-positions popular content nightly (push CDN).
- **Pre-warming**: for a scheduled premiere or trending video, push to edges ahead of demand.
- **Cost**: storage tiers (cold renditions for old unpopular videos re-encoded on demand? YouTube keeps all; Netflix has a small catalog), codec choice (AV1/HEVC saves 30–50% egress at higher encode cost — the knob interviewers like).
- Playback start: manifest + first segment ~ 2 round trips; keep first segments short (2 s).
- Private/DRM: signed manifest URLs; DRM license server for premium.

## 8. View counts & analytics

Don't `UPDATE videos SET views = views + 1` 30k times/s. Client sends view events → Kafka → stream aggregation (Flink) → per-video counters in Redis (`INCR`, hot key sharded for viral videos) → flushed to DB each minute. Approximate real-time counts are fine; exact counts computed in batch for payouts.

## 9. Wrap-up

- Metrics: time-to-ready p50/p99 for uploads, transcode queue depth, CDN hit ratio, rebuffer ratio, playback start time, origin egress.
- Degradation: transcoding backed up → still publish 360p first; CDN region down → DNS fail over to another region; metadata DB down → cached metadata keeps playback working.
- SPOF: orchestrator must be HA (it's a workflow engine with persisted state).

## Deep-dive ladders (Bad → Good → Great)

**Upload & transcode**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Upload through the API server; transcode the whole file in one worker | servers choke on GBs; a 2-hour video takes hours serially; a crash restarts from zero |
| 🟨 Good | Presigned multipart upload; S3 event → queue → worker transcodes per resolution | servers stay stateless; parallel across videos |
| 🟩 Great | Split into GOP-aligned chunks → parallel encode jobs per (chunk, rendition) → stitch/package; orchestrator with retries, idempotent outputs, priority, progressive 360p-first | minutes instead of hours; spot instances safe; partial availability |

**Serving**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Stream from origin storage | 30 Tbps cannot come from origin; latency across continents |
| 🟨 Good | HLS/DASH segments on a CDN with adaptive bitrate | immutable segments cache perfectly; 99% hit rates |
| 🟩 Great | + origin shield, pre-warming for premieres, codec choice (AV1/HEVC) vs encode cost, ISP-embedded caches, signed URLs/DRM | cost-aware and ops-aware delivery |

## Common follow-ups

- *Live streaming?* Ingest via RTMP/SRT → real-time transcoder → short segments (1–2 s) with a rolling manifest; latency 3–10 s (LL-HLS lower); same CDN; chat via WebSocket fan-out.
- *Deduplicate identical uploads?* Hash the original; if seen, reuse renditions.
- *Why not store videos in the DB?* Size, streaming, egress — the DB holds pointers.
- *Recommendations?* Separate system: offline candidate generation + online ranking; out of scope unless asked.

## Level expectations

| Mid-level (L4) | Senior (L5) | Staff (L6) |
|---|---|---|
| Upload to blob, transcode async, CDN; metadata DB | Chunked parallel transcoding DAG with idempotent jobs; ABR; CDN tiers; view-count pipeline; numbers for storage/egress/compute | Codec/egress cost tradeoffs, Open-Connect-style edge placement, live streaming variant, dedup, content moderation pipeline placement |
