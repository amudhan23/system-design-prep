# Pattern 6 — Handling Large Blobs

**Recognize it:** images, video, audio, PDFs, backups, datasets, ML artifacts. Anything over ~1 MB, or anything you'd be tempted to put in a `BYTEA`/`BLOB` column. The core rule: **bytes never pass through your application servers.**

## The ladder

```mermaid
flowchart LR
    A["Bad: upload through the API<br/>server into the DB or local disk"] --> B["Good: presigned URL →<br/>client uploads straight to S3;<br/>DB stores metadata + key"]
    B --> C["Great: multipart/resumable uploads,<br/>async processing on object-created events,<br/>CDN with signed URLs, lifecycle tiers,<br/>content-addressed dedup"]
```

## The reference flow

```mermaid
sequenceDiagram
    participant C as Client
    participant API as API
    participant DB as Metadata DB
    participant S3 as Object store
    participant Q as Events / workers
    participant CDN as CDN
    C->>API: POST /files {name, size, type}
    API->>DB: insert (status=PENDING, key=…)
    API-->>C: {file_id, presigned PUT url (15 min), [part urls]}
    C->>S3: PUT bytes (multipart, parallel, resumable)
    S3-->>Q: object-created event
    Q->>DB: status=READY (+ derived: thumbnails, transcodes)
    C->>API: GET /files/{id}
    API-->>C: {signed CDN url (1 h)}
    C->>CDN: GET → edge cache → S3 on miss
```

## Decisions

| Decision | Options | Default |
|---|---|---|
| Upload path | presigned PUT (S3/GCS/Azure) · multipart for > ~100 MB · resumable (client asks which parts exist) | presigned; multipart above 100 MB |
| Key scheme | `/{owner}/{file_id}/{version}` or content hash | never user-supplied names; content hash if dedup matters |
| Metadata | DB row: owner, key, size, mime, checksum, status, created | always; the row is how you know a half-finished upload exists |
| Serving | public immutable + versioned URL + long max-age · private → signed URL/cookie, short TTL | CDN in front of everything |
| Processing | S3 event → queue → workers (thumbnail, transcode, virus scan, OCR) | see [long-running tasks](02-long-running-tasks.md) |
| Lifecycle | hot → infrequent → archive after N days; delete orphans whose DB row is missing/PENDING > 24 h | say it — it's cost and hygiene |
| Durability / DR | object stores are 11-nines; cross-region replication for critical data | one sentence |

## The probes

- *Upload fails halfway?* → multipart: completed parts are kept; client resumes. DB row stays PENDING; a sweeper cleans up abandoned uploads.
- *How do you keep DB and storage in sync?* → write the metadata row first (PENDING), flip to READY on the storage event; reads only return READY rows; GC reconciles.
- *Large downloads / video seeking?* → HTTP `Range` requests; HLS/DASH segments for video.
- *Dedup?* → content-addressed chunks (SHA-256) with ref counts ([Dropbox](../03-case-studies/07-dropbox.md)).
- *Security?* → presigned URLs scoped to one key, short expiry, size/content-type conditions; virus scan before READY; never trust client-reported mime.
- *Why not store small images in the DB?* → it works for < 100 KB at small scale, but backups, replication, and cache efficiency all get worse; just use the object store.

## Used in

[YouTube](../03-case-studies/05-youtube.md) · [Dropbox](../03-case-studies/07-dropbox.md) · [Chat media](../03-case-studies/04-chat-whatsapp.md) · [Instagram sketch](../03-case-studies/21-quick-sketches.md) · fundamentals: [blob storage](../01-fundamentals/11-blob-storage.md), [CDN](../01-fundamentals/03-cdn.md)
