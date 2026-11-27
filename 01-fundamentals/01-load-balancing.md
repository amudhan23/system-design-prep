# Load Balancing

**One line:** spread requests across many stateless servers so no single server is a bottleneck or a single point of failure.

```mermaid
flowchart LR
    C1[Client] & C2[Client] & C3[Client] --> DNS[DNS\nround-robin / GeoDNS]
    DNS --> LB1[L4/L7 Load balancer\nactive]
    DNS -.-> LB2[Load balancer\nstandby]
    LB1 --> S1[App server 1]
    LB1 --> S2[App server 2]
    LB1 --> S3[App server 3]
    LB1 -. health checks .-> S1 & S2 & S3
```

## Where load balancing happens (all layers, bottom to top)

| Layer | Mechanism | Notes |
|---|---|---|
| DNS | Return different IPs per lookup; GeoDNS routes to nearest region | Coarse; clients cache DNS, so failover is slow (TTL) |
| L4 (transport) | Routes by IP:port, TCP/UDP. Doesn't read the request | Very fast, millions of conns; can't route by URL. e.g. AWS NLB, IPVS |
| L7 (application) | Reads HTTP: path, headers, cookies. Can terminate TLS, do routing, retries, rate limits | Smarter, slower; e.g. Nginx, Envoy, HAProxy, AWS ALB |
| Client-side | Client gets the server list (from a registry) and picks | Used in service meshes / gRPC; no LB hop |

## Algorithms

| Algorithm | When |
|---|---|
| Round robin | Default; homogeneous servers, stateless |
| Weighted round robin | Heterogeneous servers, canary deploys (1% to new version) |
| Least connections | Long-lived or variable-duration requests (WebSockets, uploads) |
| Least response time | Latency-sensitive, backends vary in speed |
| IP hash / consistent hash | **Sticky** routing: same client → same server (sessions, WebSocket, per-user caches). See [consistent hashing](07-consistent-hashing.md) |
| Random (power of two choices) | Pick 2 at random, send to less loaded — nearly as good as least-connections with no global state |

## The LB itself must not be a SPOF

- Active–passive pair with a floating virtual IP (VRRP/keepalived), or
- Multiple active LBs behind DNS / anycast (how Cloudflare & Google do it), or
- Cloud-managed LB (it's already multi-AZ).

## Health checks

LB polls `/health` every N seconds; after K failures it stops routing to that server; after M successes it adds it back. Mention **shallow** (process up) vs **deep** (can reach DB) checks — deep checks can cause cascading removal when the DB blips, so keep them cheap.

## Stateless servers are the point

Load balancing only works if any server can serve any request. So:
- Session state → external store (Redis) or signed cookies/JWTs, not server memory.
- Uploads in progress → blob storage with resumable uploads, not local disk.
- If you *must* be sticky (WebSockets), use consistent hashing and plan for what happens when a server dies (clients reconnect and re-hash).

## In the interview, say

- "Stateless API servers behind an L7 load balancer, so we scale horizontally by adding servers."
- "The LB does TLS termination, health checks, and I'll put rate limiting here too."
- "For the WebSocket tier I need least-connections + stickiness, since connections are long-lived."
- "The load balancer is HA via an active/passive pair — or I'd just use the cloud LB which is multi-AZ."

## Common follow-ups

- *What if one server is slow but not down?* → least-response-time, outlier ejection (Envoy), circuit breakers.
- *How does a new server get traffic?* → service discovery (Consul/etcd/K8s) registers it; LB picks it up; slow-start ramp.
- *Global traffic?* → GeoDNS or anycast to the nearest region; each region has its own LB tier.
