# CDN (Content Delivery Network)

**One line:** a globally distributed cache for static (and sometimes dynamic) content, sitting at the network edge close to users, so bytes don't cross oceans and your origin doesn't serve 95% of traffic.

```mermaid
flowchart LR
    U1[User in Tokyo] --> E1[Edge PoP Tokyo]
    U2[User in Paris] --> E2[Edge PoP Paris]
    E1 & E2 -->|miss| R[Regional / shield cache]
    R -->|miss| O[(Origin\nblob storage or app)]
    E1 -.->|hit, ~10 ms| U1
```

## Push vs pull

| | Pull CDN | Push CDN |
|---|---|---|
| How | Edge fetches from origin on first miss, caches for TTL | You upload content to the CDN ahead of time |
| Good for | Most things; long-tail content | Big, known-in-advance content (game releases, video libraries) |
| Downside | First request in each region is slow; stampede on origin for viral content | You manage uploads/expiry |

Mention **origin shield** (a middle-tier cache) to collapse misses from many edges into one origin request.

## What to put on the CDN

- Images, video segments, JS/CSS bundles, fonts, downloads — anything immutable.
- **Make it immutable by naming:** `app.3f9a1c.js`, `photo/<id>/<hash>.jpg`. Then `Cache-Control: max-age=31536000, immutable`. No invalidation problems — new content = new URL.
- Dynamic-but-cacheable: API responses that are identical for all users (public feed, product listings) with short TTLs (seconds). Vary by headers carefully.
- Not on the CDN: personalized responses (unless using edge compute with per-user keys), anything needing auth you can't express as a signed URL.

## Invalidation

- Best: don't — use versioned URLs.
- Otherwise: purge API (seconds to minutes to propagate), or short TTL + stale-while-revalidate.

## Private content

**Signed URLs** (origin signs `url + expiry` with a secret; edge verifies) — e.g., for a user's private photos or paid video. Or signed cookies for a whole path prefix.

## Video specifics

- Store video as **HLS/DASH segments** (2–10 s chunks, multiple bitrates). Each segment is an immutable file → perfectly CDN-able.
- Player does **adaptive bitrate**: picks a resolution per segment based on measured bandwidth.
- Live video: segments are produced continuously; short TTLs; the manifest is updated.

## Numbers to say

- CDN hit ratio for a media site: **95–99%**.
- Edge latency: ~10–30 ms vs 100+ ms cross-continent to origin.
- Cost: CDN egress is cheaper than cloud egress from origin.

## In the interview, say

- "Media goes to blob storage and is served through a CDN with versioned URLs and a one-year max-age."
- "Thumbnails are small and hot — CDN hit rate will be ~99%; origin only serves long-tail."
- "For private media I'll use signed URLs with a 1-hour expiry."
- "Video is transcoded into HLS segments at several bitrates; the CDN serves segments and the client does adaptive bitrate."
