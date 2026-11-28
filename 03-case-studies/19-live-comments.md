# Case Study 19 — Live Comments / Live Chat (Facebook Live, Twitch, YouTube Live)

**Why it's asked:** Meta's favorite real-time question. It's "chat" but with a twist: **one stream, millions of concurrent viewers**, each needing a near-real-time trickle of other people's comments. The deep dive is the fan-out shape: per-user push doesn't scale; per-*gateway* or pull does.

**Difficulty:** ★★★ · **Level:** L5 · **Time:** 45 min

**Patterns:** [real-time updates](../06-patterns/01-realtime-updates.md) · [scaling writes](../06-patterns/05-scaling-writes.md) · [scaling reads](../06-patterns/04-scaling-reads.md)

---

## 1. Requirements

**Functional**
- Viewers of a live video post comments; all viewers see new comments appear within ~1–2 s.
- Load recent comments on join; basic moderation hooks (delete, rate limit).
- Reactions (❤️ bursts) as a follow-up.

**Non-functional**
- Scale: 100M concurrent viewers across all streams; a single mega-stream can have 1M+ viewers and 10k comments/s.
- Latency: comment visible to others in < 2 s (p95). Availability over consistency: losing/skipping a comment for a viewer is acceptable; the poster must see their own.
- Comments persisted (replay after the stream, moderation).

**Hard parts:** fan-out of 10k comments/s × 1M viewers = **10 billion deliveries/s** — impossible per-user; need sampling/batching and per-gateway fan-out. Hot stream = hot partition everywhere.

## 2. Estimates

- Normal stream: 1k viewers, 10 comments/s → nothing. Design for the mega-stream.
- Mega-stream: 1M viewers ÷ 500k per gateway → **~2–10 gateways** hold *all* of its viewers (if we route by stream!) vs spread across 200 gateways (if routed by user). Batch 10k comments/s into 1-second bundles → 10 messages/s per gateway → each gateway writes 1 bundle/s to 500k sockets = 500k socket writes/s per gateway. Tight but feasible; sampling (show 100 of 10k) cuts the bytes.
- Storage: 10k comments/s × 200 B = 2 MB/s for the big stream — trivial; Cassandra keyed by `(stream_id, time bucket)`.

## 3. API

```
WS/SSE  subscribe {stream_id, since_cursor}         ← server pushes {comments:[…], cursor} batches
POST    /v1/streams/{id}/comments  {text}  Idempotency-Key   → {comment_id, ts}
GET     /v1/streams/{id}/comments?before=&limit=50   (history on join / after stream)
```
SSE is enough (viewers mostly receive); posting is a plain HTTP POST. WebSocket only if you also stream reactions/presence at high frequency.

## 4. High-level design

```mermaid
flowchart LR
    V[Viewers] -->|SSE subscribe stream 42| GW[Comment gateways\nsticky by stream_id\nconsistent hashing]
    V -->|POST comment| API[Comment API\nrate limit, moderation]
    API -->|persist| DB[("Cassandra<br/>partition: stream_id + bucket")]
    API -->|publish| PS[[Pub/Sub\ntopic per stream\nRedis / Kafka]]
    PS --> GW
    GW -->|batch every 500ms-1s\nsample if > N| V
    API --> REG[(Stream → gateways\nregistry)]
    MOD[Moderation / ML] --> API
```

**Key decision: route viewers to gateways by `stream_id`**, not `user_id`. Then a comment for stream 42 is published once to the handful of gateways serving it, and each gateway fans out locally to its sockets. (Chat routes by user because conversations are small and users have many; live video is the opposite.)

## 5. Deep dive A — fan-out for the mega-stream

```mermaid
flowchart LR
    C[10k comments/s] --> API[API] --> T[[topic: stream 42]]
    T --> G1[Gateway A\n500k viewers] & G2[Gateway B\n500k viewers] & G3[Gateway C\n...]
    G1 -->|every 1s: one bundle\nof ≤100 sampled comments| S1[500k sockets]
```

- **Batch**: gateways accumulate comments for 500 ms–1 s and write one bundle per socket (one syscall per viewer per second instead of 10k).
- **Sample/cap**: humans can't read 10k comments/s; show at most ~50–100/s. Keep every comment durably, but push a sampled subset — prioritize friends' comments, verified users, high-engagement; always include the viewer's own comment (inject client-side on ack).
- **Hierarchical fan-out** if gateways per stream grow: pub/sub → regional relays → gateways.
- **Hot topic**: a single Redis pub/sub channel for stream 42 serving 10 gateways is fine (Redis fan-out cost = subscribers, which is ~10, not 1M). Kafka also fine (one partition, 10 consumers).
- **Gateway capacity**: 500k sockets × 1 write/s is the budget; back-pressure by increasing the batch window (2 s) under load — graceful degradation that viewers barely notice.
- **Alternative: pull** — viewers poll `GET /comments?since=` every 2 s from a Redis list per stream behind a CDN with 1 s TTL. Honest senior answer: "for the top-10 streams I might just serve a 1-second-cached CDN response; it's cheaper than sockets." Hybrid: push for normal streams, cached pull for mega-streams.

## 6. Deep dive B — the write path & persistence

- Comment API: auth, per-user rate limit (e.g. 1 comment/s), spam/toxicity classifier (async; publish immediately, retract if flagged, or sync for a 50 ms model), profanity filter sync.
- Persist to Cassandra `(stream_id, minute_bucket)` partition, clustering by `comment_id` (Snowflake, time-ordered). Hot partition for the big stream: 10k writes/s onto one partition is too much for one node → bucket by `(stream_id, second)` or add a salt `(stream_id, minute, shard 0..9)` and merge on read.
- Publish after persisting (or outbox) so a dropped pub/sub message isn't a lost comment; viewers who missed it (reconnect) catch up via history by cursor.
- Poster's experience: optimistic UI — show their comment immediately, confirm on ack.

## 7. Deep dive C — join, reconnect, ordering

- On join: fetch the last 50 from the DB/cache (`stream:42:recent` Redis list capped at 200), then subscribe with cursor = last comment ID; gateway sends everything after it. Gap fill on reconnect the same way.
- Ordering: by `comment_id` (time-ordered IDs; slight reordering across API servers is fine — approximate order is acceptable, say so).
- Viewer presence counts ("1.2M watching"): approximate — each gateway reports its socket count per stream every few seconds to Redis; sum; HyperLogLog if you need unique viewers across reconnects.

## 8. Reactions (follow-up)

❤️ bursts at 100k/s: don't deliver individually; aggregate per second per gateway (`{heart: 4321}`) and animate client-side. Counters via Redis `INCRBY` with sharded keys, flushed to the DB periodically.

## 9. Wrap-up

- Metrics: comment delivery latency (post → seen), gateway socket count and write backlog, batch window size (degradation signal), pub/sub lag, drop/sample ratio, moderation lag.
- Degradation: increase batch interval → sample harder → fall back to cached pull; comments are always persisted so nothing is lost for replay.
- Multi-region: viewers connect to local gateways; the stream's pub/sub is bridged across regions (one publish per region).

## Common follow-ups

- *Why not route by user like chat?* → a comment would need 1M lookups/publishes; routing by stream makes it ~10.
- *Why SSE not WebSocket?* → viewers mostly receive; SSE auto-reconnects and works over HTTP/CDN; posting is an HTTP POST.
- *Twitch chat with 1M viewers?* → exactly this; IRC-style servers with per-channel fan-out and sampling/slow-mode.
- *Exactly-once delivery to viewers?* → not needed; at-most-once with gap fill on reconnect is the right tradeoff here (say it).

## Level expectations

| Mid-level | Senior | Staff |
|---|---|---|
| WebSocket servers + pub/sub + DB; persists comments; history endpoint | Routes by stream, batches and samples, hot-partition write path, join/reconnect cursors, SSE vs WS reasoning, cached-pull hybrid | Hierarchical fan-out across regions, cost model (sockets vs CDN pull), moderation pipeline placement, presence counting at scale, how Twitch/FB Live actually do it |
