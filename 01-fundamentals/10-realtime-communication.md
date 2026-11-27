# Real-time Communication: Polling, Long Polling, SSE, WebSockets

**One line:** HTTP is request/response; when the *server* has news (chat message, price tick, notification), you need one of four ways to push it.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    Note over C,S: Short polling
    C->>S: GET /updates
    S-->>C: [] (nothing)
    C->>S: GET /updates (2s later)
    S-->>C: [msg]
    Note over C,S: Long polling
    C->>S: GET /updates (held open)
    S-->>C: [msg] (when something arrives, or timeout ~30s)
    C->>S: GET /updates (immediately re-issue)
    Note over C,S: SSE (one-way stream)
    C->>S: GET /stream  (Accept: text/event-stream)
    S-->>C: event: msg1
    S-->>C: event: msg2
    Note over C,S: WebSocket (two-way)
    C->>S: HTTP Upgrade: websocket
    S-->>C: 101 Switching Protocols
    C-)S: frame
    S-)C: frame
```

| | Short polling | Long polling | SSE | WebSocket |
|---|---|---|---|---|
| Direction | client pulls | client pulls (held) | server → client | both |
| Latency | poll interval | ~instant | ~instant | ~instant |
| Server cost | wasted requests | one open conn per client | one open conn | one open conn, stateful |
| Through proxies/LBs | trivial | fine | fine (HTTP) | needs LB support, stickiness |
| Reconnect / resume | n/a | n/a | **built-in** (`Last-Event-ID`, auto-retry) | you implement |
| Use | rare updates, simplicity | legacy / simple notifications | feeds, notifications, live scores, LLM token streaming | chat, collaborative editing, games, trading |

**Rule of thumb:** if the client only *receives*, use SSE; if it must also *send* at low latency, WebSocket. If updates are infrequent (< every 30 s) and simplicity matters, long polling is fine — say so, it shows judgment.

## Designing a WebSocket tier (the part that gets deep-dived)

```mermaid
flowchart LR
    U1[User A] -->|ws| G1[WS gateway 1]
    U2[User B] -->|ws| G2[WS gateway 2]
    G1 & G2 --> Reg[(Connection registry\nuser → gateway\nRedis)]
    Svc[Message service] -->|lookup B| Reg
    Svc -->|deliver via| PS[[Pub/Sub\nRedis / Kafka]]
    PS --> G2
```

1. **Gateways are stateful** (hold connections). Each handles ~100k–1M connections. Scale by adding gateways behind an L4 LB with least-connections.
2. **Registry**: on connect, gateway writes `user_id → gateway_id` to Redis with a TTL heartbeat; on disconnect, deletes.
3. **Delivery**: a backend service looks up the target's gateway and publishes to that gateway's channel (Redis pub/sub) — or every gateway subscribes to a topic per user it holds.
4. **Offline**: if no entry in the registry, store the message and send a push notification (APNs/FCM).
5. **Reconnect**: client reconnects with the last received message ID; server replays from the message store. Gateways are disposable.
6. **Heartbeats** (ping/pong every ~30 s) detect dead connections through NATs and proxies.
7. **Fan-out to a group**: look up all members' gateways; publish once per *gateway*, not per user.

## Scale numbers

- One gateway: ~500k connections (memory ~10 KB each → 5 GB) is a reasonable claim.
- 100M concurrent users → ~200 gateways. The registry has 100M entries × ~50 B = 5 GB → Redis cluster.

## In the interview, say

- "Clients hold a WebSocket to a gateway tier; a Redis registry maps user → gateway; messages are routed via pub/sub to the right gateway."
- "For the notification feed I'll use SSE — one-way, auto-reconnect, works over plain HTTP."
- "Gateways are stateless *except* for the connections, so losing one just means those clients reconnect and resync from their last message ID."
- "Long polling would be acceptable for [X] since updates are rare; I'm choosing WebSockets because [Y] needs sub-second bidirectional."
