# Fundamentals — the building blocks

One page per block. Each has: a one-line definition, a diagram, the tradeoffs, and **"In the interview, say"** — the exact sentences that earn points.

| # | Topic | The question it answers |
|---|---|---|
| 01 | [Load balancing](01-load-balancing.md) | How do I scale stateless servers and avoid a SPOF? |
| 02 | [Caching](02-caching.md) | How do I make reads fast and protect the DB? (stampede, hot keys, invalidation) |
| 03 | [CDN](03-cdn.md) | How do I serve static/media at global scale? |
| 04 | [Database replication](04-database-replication.md) | How do I survive a DB failure and scale reads? (lag, failover, quorums) |
| 05 | [Database sharding](05-database-sharding.md) | How do I scale writes and data size? (shard keys, hotspots, rebalancing) |
| 06 | [Consistency & CAP/PACELC](06-consistency-and-cap.md) | Where do I need strong consistency, and what does it cost? |
| 07 | [Consistent hashing](07-consistent-hashing.md) | How do I add/remove nodes without remapping everything? |
| 08 | [Message queues & streams](08-message-queues.md) | How do I decouple, buffer, fan out, and deliver at-least-once safely? |
| 09 | [Storage engines & DB choice](09-storage-engines-and-indexes.md) | B-tree vs LSM; which database for which workload? |
| 10 | [Real-time communication](10-realtime-communication.md) | Polling vs long-poll vs SSE vs WebSocket; designing a WebSocket tier |
| 11 | [Blob storage](11-blob-storage.md) | Where do files/media live and how do uploads work? |
| 12 | [Search & inverted index](12-search-and-inverted-index.md) | How does full-text search work and stay in sync? |
| 13 | [Geospatial indexing](13-geospatial-indexing.md) | How do "nearby" queries work? (geohash, quadtree, H3) |
| 14 | [API design & idempotency](14-api-design-and-idempotency.md) | What does a realistic API look like, and how are retries made safe? |
| 15 | [Distributed transactions](15-distributed-transactions.md) | 2PC vs sagas vs outbox vs locks vs optimistic concurrency |
| 16 | [Observability & resilience](16-observability-and-resilience.md) | How do I know it's broken, and keep it mostly working? |

## How the blocks compose (the "generic" architecture)

```mermaid
flowchart TB
    Client[Clients: web / mobile] --> CDN[CDN]
    Client --> DNS[DNS / GeoDNS] --> LB[Load balancer]
    LB --> GW[API gateway\nauth, rate limit, routing]
    GW --> Svc1[Service A]
    GW --> Svc2[Service B]
    GW --> WS[WebSocket gateway]
    Svc1 --> Cache[(Redis cache)]
    Svc1 --> DB[(Primary DB\nleader + replicas, sharded)]
    Svc1 --> MQ[[Kafka]]
    MQ --> Workers[Async workers]
    Workers --> DB
    Workers --> Search[(Elasticsearch)]
    Workers --> Notif[Notification svc] --> WS
    Svc2 --> Blob[(Object storage)]
    CDN --> Blob
    Svc1 & Svc2 & Workers -.-> Obs[Metrics / logs / traces]
```

Every case study in [03-case-studies](../03-case-studies/README.md) is a specialization of this picture. The interview is about *which* parts you need, *why*, and what breaks.
