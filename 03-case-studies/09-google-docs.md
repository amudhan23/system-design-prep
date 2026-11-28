# Case Study 09 — Collaborative Editing (Google Docs / Figma / Notion)

**Why it's asked:** Google asks it; it tests real-time bidirectional sync, **conflict resolution (OT vs CRDT)**, and stateful servers with persistence. You're not expected to derive OT in 45 minutes — you're expected to know what the options are, pick one, and design the system around it.

**Difficulty:** ★★★ · **Level:** L5–L6 · **Time:** 45 min

**Patterns:** [real-time updates](../06-patterns/01-realtime-updates.md) · [contention](../06-patterns/03-contention.md) (merging)

---

## 1. Requirements

**Functional**
- Multiple users edit the same document simultaneously; everyone sees everyone's changes within ~100s of ms.
- Cursors/presence; document history/versions; offline edits reconcile when back.
- Permissions (defer details).

**Non-functional**
- **Convergence**: all clients end with the same document regardless of message order.
- **Intention preservation**: your edit does what you meant even if others edited concurrently.
- Low latency (local edits appear instantly; remote within ~200 ms).
- Durability (never lose an edit); scale: millions of docs, typically < 100 concurrent editors per doc.

**Hard part:** concurrent edit merging and the stateful per-document session that makes it fast.

## 2. The core problem

Alice and Bob both start with `"cat"`. Alice inserts `"s"` at index 3 → `"cats"`. Bob deletes index 0 → `"at"`. If Bob's client naively applies Alice's "insert at 3" after his delete, he gets `"at" + s at index 3` = out of bounds / wrong. Positions shift. Need a merge discipline.

## 3. Options: OT vs CRDT

```mermaid
flowchart TB
    subgraph OT [Operational Transformation]
        o1[Ops: insert pos, delete pos] --> o2[Central server orders ops\ntransforms each incoming op\nagainst concurrent ones]
        o2 --> o3[Simple ops, small payloads\nneeds a server as the sequencer]
    end
    subgraph CRDT [CRDT e.g. Yjs, Automerge, RGA]
        c1[Every character has a unique ID\n+ reference to its left neighbor] --> c2[Ops commute: apply in any order,\nsame result. No central transform]
        c2 --> c3[Peer-to-peer & offline friendly\nmore metadata per char, tombstones]
    end
```

| | OT (Google Docs, Etherpad) | CRDT (Figma, Apple Notes, Yjs-based apps) |
|---|---|---|
| Needs a central server | **Yes** (to order ops) | No (but usually has one for persistence/relay) |
| Offline / P2P | awkward | natural |
| Payload / memory | small | larger (IDs, tombstones; modern CRDTs compress well) |
| Complexity | transform functions are subtle to get right | library handles it; data-model constraints |
| Rich text / structured docs | mature in Docs | Yjs/Automerge handle rich text, trees |

**Pick for the interview:** either, with a reason. "I'll use OT with a central sequencer per document because we control the server, it keeps payloads small, and it's proven at Google Docs scale. If offline-first or P2P were the priority, I'd use a CRDT like Yjs." Then move on — the system design matters more than the algorithm internals.

## 4. API

```
WS  join      {doc_id, since_version}       → {snapshot | ops since version, version}
WS  op        {doc_id, base_version, op}    → ack {version}  |  transformed ops from others
WS  presence  {cursor, selection}           → broadcast
GET /v1/docs/{id}/versions, /v1/docs/{id}?version=
```

## 5. High-level design

```mermaid
flowchart LR
    A[Alice] <-->|WS| GW[WS gateway]
    B[Bob] <-->|WS| GW
    GW --> DS[Doc session service\none leader per doc\nholds doc state + op log in memory]
    DS -->|append ops| LOG[(Op log\nKafka or DB, per doc)]
    DS -->|snapshot every N ops| SNAP[(Snapshots\nblob store)]
    DS -->|metadata| DB[(Docs DB\nperms, titles)]
    REG[(Doc → session server\nregistry)] -.-> GW
```

- **Doc session service**: for each open doc, exactly one server instance is the sequencer (consistent hashing on `doc_id` → server; registry in ZooKeeper/etcd or Redis). It keeps the current doc + recent ops in memory, assigns version numbers, transforms (OT) or merges (CRDT), broadcasts to connected clients, and appends to a durable log.
- **Clients** apply their own edits immediately (optimistic), send to the server with `base_version`, and buffer until acked; incoming remote ops are transformed against the local pending buffer. This is the standard client-side OT model.

## 6. Deep dive A — the per-document session (stateful, but recoverable)

- Why stateful: transforming ops requires the recent op history in memory; routing every op for a doc to one process gives total order cheaply.
- **Durability**: every op is appended to the log (Kafka topic partitioned by doc_id, or a `doc_ops(doc_id, version, op)` table) *before* the ack. Periodic **snapshots** (every 100 ops or 30 s) to blob storage so recovery doesn't replay from the beginning.
- **Failover**: session server dies → registry lease expires → clients reconnect to the new owner (consistent hashing) → it loads latest snapshot + replays ops after it → clients resend un-acked ops with `base_version` → server transforms as usual. Lost: nothing (ops were logged before ack). Time: seconds.
- **Idle docs**: evict session after N minutes idle; next open reloads from snapshot. Memory per hot doc: doc size + window of ops (~MBs); a server can host thousands.
- **Hot doc** (10k viewers, e.g. a company all-hands doc): editors are few; viewers get a read-only fan-out via a pub/sub tier (the session publishes each committed op once; viewer gateways broadcast). Separate read fan-out from the write sequencer.

## 7. Deep dive B — the OT loop (just enough)

1. Client at version 10 makes op `o`; applies locally; sends `(o, base=10)`.
2. Server is at version 12 (two ops from others since 10). It transforms `o` against ops 11, 12 → `o'`; applies; version 13; appends to log; broadcasts `o'` to everyone; acks client with 13.
3. Client receives others' ops 11, 12 before its ack: it transforms them against its pending `o` so its local view stays consistent; on ack it clears pending.
Transform functions exist for insert/delete pairs (and for rich-text attributes). Say: "I'd use a library (ShareDB/ot.js) rather than hand-write the transforms."

## 8. Offline & history

- Offline: client buffers ops; on reconnect sends them with the old base; server transforms against everything since → it merges (may produce odd results after *long* divergence; CRDTs behave better here — mention).
- History: op log + snapshots give every version for free; "named versions" = pointers; "show changes" = diff between snapshots.
- Comments/suggestions: anchored to CRDT/OT-stable positions (relative to character IDs or tracked through transforms).

## 9. Presence & cursors

Ephemeral: cursor positions broadcast via the same WS session, not logged; throttled to ~10/s; expressed in doc coordinates that get transformed like ops so they don't drift.

## 10. Wrap-up

- Metrics: op round-trip p99, session failover time, op log lag, doc load time, ops/sec per hot doc.
- Degradation: log slow → ack slower (never ack before durable); session server overload → shed viewers first (read-only), keep editors.
- Permissions checked at join and per op (role cached in session).
- Multi-region: a doc's sequencer lives in one region (home region by owner); remote editors pay ~100 ms RTT — acceptable; or CRDT with multi-master if truly global P2P is required.

## Deep-dive ladders (Bad → Good → Great)

**Concurrent edits**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Lock the document while someone edits / last-write-wins on save | no real-time collaboration or lost edits |
| 🟨 Good | OT with a central sequencer per document (or a CRDT library) | converges with intention preservation; proven |
| 🟩 Great | + durable op log before ack, snapshots, fast failover of the per-doc leader, offline buffering, read-only viewer fan-out separated from the write path | correct and resilient at scale |

## Common follow-ups

- *Why not last-write-wins on the whole doc?* Loses edits; unacceptable.
- *Why one server per doc — isn't that a SPOF?* It's a *leader*, with fast failover and durable log; same as a DB primary.
- *Figma?* CRDT-like per-property LWW on a tree of objects, with a central server for ordering; works because design objects' properties are independent.
- *Spreadsheet?* Same architecture; ops are cell-level; dependencies (formulas) recomputed server-side or client-side.

## Level expectations

| Mid-level (L4) | Senior (L5) | Staff (L6) |
|---|---|---|
| WebSockets + server applies edits in order; versions | OT vs CRDT with a decision; per-doc session + registry; op log + snapshots; failover; presence; offline handling | Rich-text/structured OT limits, CRDT metadata costs, multi-region sequencer placement, comments anchoring, Figma/Docs architecture comparisons |
