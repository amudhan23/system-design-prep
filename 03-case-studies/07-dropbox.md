# Case Study 07 — File Sync & Storage (Dropbox / Google Drive)

**Why it's asked:** chunking, deduplication, delta sync, metadata consistency, and conflict handling — a different flavor from feed/chat problems. Also "design S3" is the infra cousin.

**Difficulty:** ★★★ · **Level:** L5 · **Time:** 45 min

**Patterns:** [large blobs](../06-patterns/06-large-blobs.md) · [contention](../06-patterns/03-contention.md) (versions)

---

## 1. Requirements

**Functional**
- Upload/download files from desktop/mobile/web; folders.
- **Sync**: a change on one device appears on the user's other devices.
- File history/versions; sharing a file/folder with other users (basic).

**Non-functional**
- **Durability is paramount** (never lose a file) — 11 nines; **consistency for metadata** (a listing must not show a file that doesn't exist).
- Bandwidth-efficient sync (only changed bytes); resumable uploads.
- Scale: 500M users, 1B files/day changed, average file 1 MB, petabytes total.

**Hard parts:** efficient delta sync with chunking + dedup; metadata consistency across devices; conflicts.

## 2. Estimates

- 1B file changes/day → ~12k/s avg, 50k peak metadata writes; strong-consistency DB, sharded by user.
- Bytes: 1B × 1 MB = 1 PB/day raw; dedup + delta cut this a lot (Dropbox reports large savings). Blob store handles it.
- Chunks: 4 MB chunk size → most files are 1 chunk; large files hundreds.

## 3. API

```
POST /v1/files/{id}/commit      {name, parent_id, chunk_hashes[], size, base_version} → {version} | 409 conflict
GET  /v1/chunks/missing         {hashes[]} → {missing[]}         (which chunks do I need to upload?)
PUT  /v1/chunks/{sha256}        bytes (pre-signed to blob store)
GET  /v1/files/{id}/versions/{v} → {chunk_hashes[]} → download chunks via signed URLs
GET  /v1/changes?cursor=        → long-poll / stream of metadata changes for this user (sync)
```

## 4. Data model

```
files(id, owner_id, parent_id, name, current_version, is_dir, deleted)          -- sharded by owner_id
file_versions(file_id, version, size, chunk_list[sha256...], modified_at, device_id)
chunks(sha256 PK, size, blob_key, ref_count)        -- global dedup table (content-addressed)
shares(file_id, user_id, permission)
change_log(user_id, seq, file_id, version, op)      -- per-user ordered journal for sync cursors
```
Blob store: `s3://chunks/{sha256}` — content-addressed, immutable, dedup by construction.

## 5. High-level design

```mermaid
flowchart LR
    C[Desktop client\nwatcher + chunker] -->|which chunks missing?| MS[Metadata service]
    C -->|PUT missing chunks| BLOB[(Chunk store\nS3, content-addressed)]
    C -->|commit file version| MS
    MS --> MDB[(Metadata DB\nPostgres, sharded by user)]
    MS -->|append| LOG[(Change log\nper user)]
    MS -->|notify| N[Notification service\nlong-poll / WebSocket]
    N --> C2[User's other devices]
    C2 -->|GET changes since cursor| MS
    C2 -->|download chunks| BLOB
    MS -.-> CACHE[(Metadata cache)]
```

## 6. Deep dive A — chunking, dedup, delta sync

```mermaid
flowchart LR
    F[File 20 MB] --> CH[Split into 4 MB chunks\nfixed or content-defined]
    CH --> H["sha256 each → [h1 h2 h3 h4 h5]"]
    H --> Q[Ask server: which of these\nhashes are missing?]
    Q -->|"[h3]"| U[Upload only chunk 3]
    U --> CM[Commit version:\nchunk list + base_version]
```

- **Fixed-size chunks** are simple but an insert at the start of a file shifts every chunk → all re-upload. **Content-defined chunking** (Rabin fingerprint rolling hash picks boundaries by content) keeps chunks stable under inserts → true delta sync. Mention both; pick CDC for desktop sync.
- **Dedup**: chunks keyed by hash — the same chunk uploaded by 10,000 users is stored once (`ref_count`). Cross-user dedup is a privacy consideration (hash-based "do you have this?" leaks existence) → Dropbox does it; some products only dedup per-account. Say it.
- Client keeps a local DB of `(path, mtime, size, chunk hashes)` so it only rehashes changed files (watcher via inotify/FSEvents).
- Compression per chunk before upload; encryption at rest with per-chunk keys if required.

## 7. Deep dive B — metadata consistency & sync protocol

- Metadata DB is the source of truth and **strongly consistent** (Postgres, sharded by user; a shared folder lives on the owner's shard — or a namespace shard, which is what Dropbox does).
- Every commit appends to the user's **change log** with a monotonically increasing `seq`. A device syncs by `GET /changes?cursor=seq` → applies ops in order → updates cursor. Simple, resumable, idempotent (ops are "file X is now version V").
- Push: the notification service holds long-poll/WebSocket connections; on commit, it pokes the user's other devices ("you have changes"); they pull. Pull-on-poke avoids sending payloads over the push channel and tolerates missed pokes (periodic poll as backstop).
- Downloads: get chunk list → download chunks (parallel, from CDN/blob via signed URLs) → assemble → atomic rename into place.

## 8. Deep dive C — conflicts

- Commit carries `base_version`. If `current_version != base_version` → **409**. Client resolves: for Dropbox-style, create `"report (Alice's conflicted copy).docx"` — never silently lose either version. For Google Docs-style real-time merge, see [case study 09](09-google-docs.md).
- Offline edits on two devices → both commit with the same base → second one conflicts → conflicted copy. Deterministic, no data loss.
- Rename/move/delete races: treat ops as versioned too; deletes are soft (tombstone) and recoverable for 30 days.

## 9. Sharing

`shares` table + ACL check in the metadata service; shared folders become a namespace with its own change log that each member's device subscribes to. Links: signed, optional password/expiry, served via the same chunk path.

## 10. Wrap-up

- Metrics: sync lag (commit → other device sees it), upload success rate, dedup ratio, chunk GC backlog, metadata DB p99.
- Durability: blob store cross-region replication; chunk ref-counting with a GC that only deletes chunks unreferenced for N days (safety margin); checksum scrubbing.
- Degradation: notification service down → clients fall back to periodic polling; blob region down → read from replica region.

## Deep-dive ladders (Bad → Good → Great)

**Sync efficiency**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Upload the whole file on every change | 1 MB edit → 1 GB upload for a big file |
| 🟨 Good | Fixed 4 MB chunks, hash each, upload only missing chunks; dedup by hash | delta sync for appends/edits; cross-user dedup |
| 🟩 Great | Content-defined chunking (rolling hash), compression, client-side change detection via watcher + local index, chunk GC with ref counts | stable chunks under inserts; minimal bytes; safe cleanup |

**Consistency & conflicts**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Last writer wins on the whole file | silently loses edits |
| 🟨 Good | Commit with base_version → 409 → conflicted copy | no data loss; deterministic |
| 🟩 Great | + per-user change log with cursors, poke-then-pull notifications, namespace sharding for shared folders, soft-delete tombstones | scalable, resumable sync; sharing works |

## Common follow-ups

- *Design S3 itself?* Metadata service (key → chunk locations, strongly consistent) + data nodes with replication/erasure coding + background repair; see [blob storage](../01-fundamentals/11-blob-storage.md).
- *Huge folders (1M files)?* Paginated listings, per-folder change logs, lazy-load in the client.
- *Why not rsync-style?* rsync needs both sides online and is per-pair; content-addressed chunks give dedup, history, and async sync.

## Level expectations

| Mid-level (L4) | Senior (L5) | Staff (L6) |
|---|---|---|
| Presigned upload, metadata DB, basic sync via polling | Chunking + dedup, change-log cursor sync, conflict copies, versions, sharing ACLs, strong-consistency metadata | Content-defined chunking tradeoffs, privacy of cross-user dedup, namespace sharding (Dropbox), chunk GC safety, S3-like store internals if pushed |
