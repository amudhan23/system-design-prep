# Pattern 1 — Pushing Real-time Updates

**Recognize it:** the *server* learns something and the *client* must find out quickly: a new chat message, a price tick, "your driver is 2 minutes away", a collaborator's cursor, a job finishing, live comments on a stream.

Two separate questions, and candidates conflate them:
1. **Client ↔ server protocol:** how does the update reach the device?
2. **Server-side fan-out:** how does the *right* server learn about the update, given the user is connected to one of 400 gateways?

## The ladder — protocol

```mermaid
flowchart LR
    A["Bad-ish: short polling<br/>every N seconds"] --> B["Good: long polling<br/>held request, instant-ish"]
    B --> C["Good: SSE<br/>one-way stream, auto-reconnect"]
    C --> D["Great (when needed): WebSocket<br/>bidirectional, lowest latency"]
```

| Rung | Pick when | Cost | Don't pick when |
|---|---|---|---|
| **Short polling** (GET every 5–30 s) | updates are rare, latency of seconds is fine, you want zero infra (job status, "any new notifications?") | wasted requests; trivial to run | thousands of clients polling every second |
| **Long polling** | you want near-instant delivery but can't/don't want persistent sockets (older proxies, simple backends) | one held connection per client; re-issue after each response | high-frequency updates (reconnect churn) |
| **SSE** | server→client only: feeds, notifications, live scores, dashboards, LLM token streaming | one HTTP connection per client; plain HTTP, CDN/proxy friendly, built-in `Last-Event-ID` resume | client must send lots of messages too |
| **WebSocket** | bidirectional + low latency: chat, collaborative editing, multiplayer, trading | stateful gateways, LB stickiness, heartbeats, your own reconnect/resume logic | you only needed SSE |

**Senior move:** start at the bottom. "Polling every 10 s is enough for order status; I'd only add WebSockets for the chat feature."

## The ladder — server side (getting the update to the right connection)

```mermaid
flowchart LR
    A["Bad: broadcast everything<br/>to every gateway"] --> B["Good: pub/sub<br/>(Redis/Kafka) topic per user or room;<br/>gateways subscribe for connected users"]
    B --> C["Great: consistent hashing<br/>user → gateway; services publish<br/>directly to the owning gateway"]
```

| Rung | How | Pick when |
|---|---|---|
| **Pub/sub** | Gateway subscribes to `user:{id}` (or `room:{id}`) channels for each connected client; backend publishes; Redis pub/sub or a Kafka topic per *gateway* | default; up to tens of millions of connections |
| **Stateful ring** | Hash `user_id` → gateway (consistent hashing); a registry (ZooKeeper/etcd/Redis) maps ranges → gateways; the message service sends straight to the owner | you need per-user state on the gateway (sequence numbers, collaborative doc sessions), or pub/sub fan-out cost is too high |
| **Hybrid** | registry `user → gateway_id` in Redis + per-gateway pub/sub channel | the usual real answer (see [chat](../03-case-studies/04-chat-whatsapp.md)) |

## Things interviewers probe

- **Offline clients:** store the message durably first; push a mobile notification; on reconnect, client sends `last_seen_id` and the server replays. *Never* rely on the socket for durability.
- **Reconnect storms:** a gateway dies → 500k clients reconnect at once → jittered exponential backoff on the client; gateways accept connections before fully warm; registry entries have TTLs.
- **Ordering & dedup:** per-stream sequence numbers; client dedupes by message ID; at-least-once from the server.
- **Heartbeats:** ping/pong every 30 s so NATs/proxies don't silently drop idle connections and so the registry knows who's alive.
- **Scale numbers:** ~500k–1M connections per gateway (memory-bound, ~10 KB each); 100M concurrent users → ~200 gateways.
- **Fan-out to a big room (100k viewers):** don't publish per user; publish once per gateway that has viewers of that room; or make it a pull: viewers poll a hot cache every 2 s. See [live comments](../03-case-studies/19-live-comments.md).

## Used in

[Chat](../03-case-studies/04-chat-whatsapp.md) · [Uber live tracking](../03-case-studies/06-uber.md) · [Google Docs](../03-case-studies/09-google-docs.md) · [Notifications in-app](../03-case-studies/10-notification-system.md) · [Live comments](../03-case-studies/19-live-comments.md) · [Leaderboard](../03-case-studies/15-leaderboard.md) · fundamentals: [real-time communication](../01-fundamentals/10-realtime-communication.md)
