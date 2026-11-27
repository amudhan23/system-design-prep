# Blob / Object Storage

**One line:** images, video, files, backups go in an object store (S3/GCS/Azure Blob), not the database. The DB stores metadata and the object key. Clients upload and download **directly** to/from the object store via pre-signed URLs so your servers never proxy bytes.

```mermaid
sequenceDiagram
    participant C as Client
    participant API as API server
    participant S3 as Object storage
    participant DB as Metadata DB
    participant Q as Queue
    C->>API: POST /uploads {filename, size, type}
    API->>DB: INSERT file(status=PENDING)
    API-->>C: {upload_url (pre-signed, 15 min), file_id}
    C->>S3: PUT bytes (direct, possibly multipart)
    S3-->>Q: event: object created
    Q->>API: worker marks file READY, kicks off processing
    C->>API: GET /files/{id}
    API-->>C: {cdn_url (signed if private)}
```

## Why direct upload matters

- Your API servers stay stateless and cheap; a 2 GB upload never touches them.
- Object stores give you 11 nines durability, multi-AZ, lifecycle rules, versioning for free.
- Bandwidth: S3 scales to terabits; your fleet doesn't.

## Big files

- **Multipart upload**: split into 5 MB–5 GB parts, upload in parallel, each part retried independently, "complete" call assembles. Resumable: client asks which parts are done.
- **Chunking + content hashing** (Dropbox-style): split into 4 MB chunks, hash each (SHA-256); only upload chunks the server doesn't already have → dedupe and delta sync.

## Metadata model

```
files(id, owner_id, name, size, mime, storage_key, status, checksum, created_at, version)
```
Store `storage_key = <bucket>/<owner_id>/<file_id>/<version>` — never user-supplied names (path traversal, collisions).

## Serving

- Public immutable: CDN in front, versioned URLs, long max-age.
- Private: **signed URLs** (expire in minutes) or signed cookies; or proxy through an auth-checking edge function.
- Range requests (`Range: bytes=`) for video seeking and resumable downloads.

## Durability vs availability vs cost tiers

- Hot (S3 Standard) → Infrequent Access → Glacier/Archive. Lifecycle policy moves objects after N days.
- Cross-region replication for DR.
- Erasure coding under the hood (e.g. 6+3 shards) is why durability is high without 3× storage — worth one sentence.

## Designing your own (if asked "design S3")

- **Metadata service** (strongly consistent: key → list of chunk locations) separate from **data nodes** (store chunks on disk).
- Writes: client → API → chunk placed on 3 data nodes (or erasure-coded), metadata committed after data acked.
- Reads: metadata lookup → fetch chunks → stream.
- Background: replication repair, garbage collection of orphaned chunks, checksum scrubbing.
- Consistency: object stores are usually read-after-write consistent for new objects, eventual for overwrites/deletes (S3 is now strongly consistent).

## In the interview, say

- "Clients upload directly to S3 via a pre-signed URL; the API only writes metadata. An S3 event marks the file ready and triggers processing."
- "Multipart for anything over ~100 MB so uploads are parallel and resumable."
- "The DB row has `status` so a half-finished upload is visible and can be garbage-collected."
- "Private files are served via short-lived signed CDN URLs."
