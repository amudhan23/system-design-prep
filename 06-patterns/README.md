# Common Patterns — recognize the shape, then climb the ladder

Most interview problems are 2–4 of these eight shapes glued together. Senior candidates recognize the shape in minute 4 ("this is a contention problem plus a large-blob problem"), then pick a rung on the ladder that matches the requirements — **not** the fanciest rung.

Each page has: how to recognize it → the ladder from simplest to strongest (**Bad → Good → Great** is how interviewers think about it) → when each rung is correct → the failure modes → which case studies use it.

| # | Pattern | You're in it when… | Simplest rung | Strongest rung |
|---|---|---|---|---|
| 1 | [Real-time updates](01-realtime-updates.md) | the server has news for the client (chat, live scores, notifications, collaborative cursors) | polling | WebSockets + pub/sub on a consistent-hash ring |
| 2 | [Long-running tasks](02-long-running-tasks.md) | work takes > ~1 s (transcoding, reports, imports, LLM calls) | sync with a spinner | queue + worker pool + job status + DLQ |
| 3 | [Dealing with contention](03-contention.md) | many users want the same scarce thing (last ticket, inventory, a username, a seat) | single-DB transaction | queue-serialized or consensus-backed |
| 4 | [Scaling reads](04-scaling-reads.md) | reads ≫ writes and the DB is the bottleneck | index + denormalize | replicas + multi-layer cache + CDN + precompute |
| 5 | [Scaling writes](05-scaling-writes.md) | write QPS or data size exceeds one node | vertical scale + batching | sharding + write queue + load shedding |
| 6 | [Large blobs](06-large-blobs.md) | files/images/video flow through your system | upload through the app server (bad) | presigned direct upload + CDN + lifecycle |
| 7 | [Multi-step processes](07-multi-step-processes.md) | a business operation spans several services and must survive failure (orders, payments, onboarding) | sequential calls | orchestrated saga / workflow engine with idempotent steps |
| 8 | [Proximity search](08-proximity.md) | "near me" (drivers, restaurants, friends) | bounding box in SQL | geohash/H3 cells in Redis or a geo index |

## How to use a ladder in the interview

> "There are three ways to do this. The simplest is X — fine if [requirement]. Since we need [requirement], I'll do Y. Z would be stronger but costs [latency/complexity], and nothing here justifies it."

Saying the rung you're *not* taking, and why, is worth as much as the rung you take.
