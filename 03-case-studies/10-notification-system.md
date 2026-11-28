# Case Study 10 — Notification System (push / email / SMS)

**Why it's asked:** a clean async pipeline problem: fan-out, prioritization, rate limiting per user, dedup, retries, third-party providers that fail, and user preferences. Often appears as a component inside a bigger design ("how are users notified?").

**Difficulty:** ★★☆ · **Level:** L4–L5 · **Time:** 35–45 min

**Patterns:** [long-running tasks](../06-patterns/02-long-running-tasks.md) · [multi-step](../06-patterns/07-multi-step-processes.md)

---

## 1. Requirements

**Functional**
- Internal services send notifications to users via **push (iOS/Android), email, SMS, in-app**.
- Users have preferences (channels, opt-outs, quiet hours). Templates. Scheduled sends.
- Track delivery status; analytics (sent/delivered/opened).

**Non-functional**
- **At-least-once** delivery with **dedup** (no double notifications), and **no spam**: per-user rate limits.
- Soft real-time for transactional (OTP < 5 s, "your ride arrived"); batch for marketing (millions, within minutes–hours).
- Scale: 10M notifications/min peak; providers (APNs, FCM, SES, Twilio) have their own rate limits and outages.

**Hard parts:** prioritization under load, provider failures/retries without duplicates, preferences & dedup at scale.

## 2. API

```
POST /v1/notifications     {user_ids[] | segment, template_id, params, channels[], priority, dedup_key, send_at?}   Idempotency-Key
GET  /v1/notifications/{id}/status
PUT  /v1/users/{id}/preferences   {channels, quiet_hours, categories opt-out}
POST /v1/devices                   {user_id, platform, token}
```

## 3. Data model

```
devices(user_id, platform, token, last_seen, valid)            -- push tokens; many per user
preferences(user_id, channel, category, enabled, quiet_hours)
templates(id, channel, locale, body)
notifications(id, user_id, channel, status, dedup_key, created_at, provider_msg_id)   -- status log, sharded by user
dedup: Redis SET/NX on dedup_key with TTL
rate: Redis counters per (user, category, window)
```

## 4. High-level design

```mermaid
flowchart LR
    S[Calling services] -->|POST notification| API[Notification API\nvalidate, idempotency]
    API --> Q[[Kafka\ntopics by priority: p0 / p1 / batch]]
    Q --> W[Workers\npreferences, dedup, rate limit, render template]
    W --> QP[[Per-channel queues\npush / email / sms]]
    QP --> PW[Push worker] --> APNS[APNs / FCM]
    QP --> EW[Email worker] --> SES[SES / SendGrid]
    QP --> SW[SMS worker] --> TW[Twilio]
    PW & EW & SW -->|status| ST[(Status store)]
    APNS & SES & TW -.->|webhooks: delivered/bounced| CB[Callback API] --> ST
    W --> DB[(Prefs / devices / templates\n+ cache)]
    W --> R[(Redis\ndedup, rate limits)]
    QP -.->|fail N× | DLQ[[DLQ]]
```

## 5. Deep dive A — prioritization & isolation

- **Separate topics per priority** (p0: OTP/security, p1: transactional, p2: marketing) with separate worker pools; marketing can never starve OTP. Within a channel, same split.
- Per-channel queues isolate provider slowness: Twilio being slow doesn't block push.
- Autoscale workers on lag; cap marketing throughput to provider limits (token bucket per provider).
- Scheduled sends: store in a DB table with `send_at`; a scheduler polls/uses a timing wheel and enqueues when due (or Kafka delayed topic / SQS delay).

## 6. Deep dive B — exactly-once-ish: dedup, retries, idempotency

- **Idempotency** at the API (client key) → no duplicate *requests*.
- **Dedup key** semantics: `dedup_key = "order:123:shipped"` with TTL → `SETNX` in Redis before sending; same event from two services → one notification.
- Workers consume at-least-once; before calling a provider, atomically mark `notifications.status = SENDING` (conditional update) so a redelivered message is skipped; provider call carries the notification ID as its idempotency key where supported (APNs `apns-collapse-id`, email `Message-ID`).
- **Retries** with exponential backoff; transient (429/5xx) vs permanent (invalid token → mark device invalid; bounced email → suppress). After N retries → DLQ + alert.
- Collapse: "you have 12 new likes" instead of 12 pushes (collapse key + a short batching window for low-priority categories).

## 7. Deep dive C — preferences, rate limiting, quiet hours

- Preferences cached (Redis, TTL) — checked by workers, not callers (callers shouldn't know the rules).
- Per-user rate limit per category (e.g. ≤ 3 marketing/day; no limit on OTP) via sliding window counters in Redis.
- Quiet hours → reschedule to the window end (unless p0). Timezone from the user profile.
- Opt-out/unsubscribe is a hard legal requirement (CAN-SPAM/GDPR): enforced in the worker, logged.

## 8. Providers & multi-device

- Push: one message per device token; FCM/APNs responses mark stale tokens. Rotate provider credentials; respect provider rate limits with per-provider token buckets.
- Email: handle bounces/complaints via webhooks → suppression list. Warm up IPs for reputation.
- SMS: cost! Route by country to the cheapest provider; fall back to a second provider on failure (provider abstraction layer).

## 9. Tracking & analytics

Status transitions (queued → sent → delivered → opened) are events → Kafka → warehouse. "Opened" via tracking pixel/deep-link callbacks. Keep a per-notification status row for the API.

## 10. Wrap-up

- Metrics: end-to-end latency by priority (p0 < 5 s), queue lag per topic, provider error rate, bounce/invalid-token rate, DLQ size, send volume per user (spam guard).
- Degradation: provider down → failover provider or hold in queue (push) / retry later; preferences DB down → use cache; if cache cold, p0 still sends, marketing pauses (fail safe).
- Security: templates escape params; never log OTP bodies; tokens encrypted at rest.

## Deep-dive ladders (Bad → Good → Great)

**Reliability without spam**

| | Approach | Why it's at this rung |
|---|---|---|
| 🟥 Bad | Services call APNs/Twilio directly | duplicates on retry; no preferences; provider outage = feature outage |
| 🟨 Good | Central API → Kafka → workers → per-channel queues → providers; retries + DLQ | decoupled, durable, retryable |
| 🟩 Great | + idempotency key + dedup key + conditional SENDING claim, priority topics with isolated pools, per-user rate limits/quiet hours, provider failover, collapse/batching | effectively-once, fair, and resilient |

## Common follow-ups

- *Marketing blast to 50M users?* Segment service resolves user IDs in batches (paged) → producer writes 50M messages to the batch topic over minutes; workers throttle by provider; never a single giant request.
- *In-app notifications?* Store in a per-user inbox table/cache (like a feed) + WebSocket/SSE push of "new badge"; read on open.
- *Exactly once?* Not possible across a third party; at-least-once + dedup + collapse is the honest answer.

## Level expectations

| Mid-level (L4) | Senior (L5) | Staff (L6) |
|---|---|---|
| Queue + workers + provider SDKs | Priority isolation, dedup at three levels, preference/rate enforcement in workers, status tracking via webhooks, scheduled sends | Provider cost routing, deliverability (IP warming, suppression), marketing blast pipeline, compliance, observability of end-to-end latency per priority |
