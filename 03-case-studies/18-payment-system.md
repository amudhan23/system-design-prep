# Case Study 18 — Payment System (checkout → charge → ledger → reconciliation)

**Why it's asked:** money makes every distributed-systems problem sharp: idempotency, exactly-once effects, consistency, auditability, third-party failure. Asked at Stripe/Square (obviously), Amazon, Meta (Marketplace), Uber. Alex Xu Vol 2 ch. 11.

**Difficulty:** ★★★ · **Level:** L5–L6 · **Time:** 45 min

**Patterns:** [multi-step](../06-patterns/07-multi-step-processes.md) · [contention](../06-patterns/03-contention.md) · [long-running tasks](../06-patterns/02-long-running-tasks.md)

---

## 1. Requirements

**Functional**
- Pay-in: a buyer pays for an order (card/wallet via a PSP like Stripe/Adyen); the merchant's balance is credited.
- Pay-out: merchants get paid to their bank (batched).
- Refunds; payment status; a **ledger** that explains every balance.

**Non-functional**
- **Correctness over everything**: never double-charge, never lose a payment, balances always reconcile; auditable (immutable history).
- Reliability with an unreliable partner (PSP timeouts, webhooks delayed/duplicated/out-of-order).
- Scale is modest (1–10k payments/s peak) — throughput is *not* the hard part; correctness is. Say this.
- Security/compliance: PCI scope minimized — **card data never touches our servers** (PSP tokenization).

**Hard parts:** idempotency end-to-end; the saga across PSP + ledger + order; reconciliation with the PSP; double-entry ledger design.

## 2. API

```
POST /v1/payment-intents   Idempotency-Key: <uuid>   {order_id, amount, currency, payment_method_token}
      → 201 {intent_id, status: REQUIRES_ACTION|PROCESSING|SUCCEEDED|FAILED, client_secret}
GET  /v1/payment-intents/{id}
POST /v1/refunds           Idempotency-Key   {intent_id, amount}
POST /webhooks/psp         (PSP → us: payment.succeeded / failed / dispute.created)   — verify signature, dedupe by event id
```
Amounts are **integers in minor units** (cents) with a currency — never floats. Say it.

## 3. Data model

```
payment_intents(id, order_id, buyer_id, merchant_id, amount, currency, status, psp_ref, idempotency_key UNIQUE, created_at, version)
ledger_entries(id, txn_id, account_id, direction[DEBIT|CREDIT], amount, currency, created_at)       -- append-only, immutable
ledger_txns(txn_id, type, reference (intent_id/refund_id/payout_id), posted_at)                       -- a txn's entries must sum to zero
accounts(id, owner_type[buyer|merchant|platform|psp_receivable], currency, balance_cached, version)
psp_events(event_id PK, type, payload, received_at, processed_at)                                     -- webhook dedupe
payouts(id, merchant_id, amount, status, bank_ref, period)
```
Postgres (or Spanner/CockroachDB if multi-region strong consistency is required): ACID is exactly what we want. Shard by `merchant_id` later; a payment and its ledger entries must be on one shard.

## 4. High-level design

```mermaid
flowchart LR
    B[Buyer client] -->|tokenized card via PSP SDK| PSP[PSP\nStripe / Adyen]
    B -->|POST payment-intent + Idempotency-Key| API[Payment service]
    API --> DB[(Payments DB\nintents, ledger)]
    API -->|"charge, idempotency key = intent_id"| PSP
    PSP -->|webhook: succeeded / failed| WH[Webhook handler\nverify, dedupe]
    WH --> DB
    WH -->|outbox| K[[Kafka: payment events]]
    K --> ORD[Order service]
    K --> NOTIF[Notifications]
    K --> LED[Ledger poster]
    LED --> DB
    REC[Reconciliation job\ndaily: PSP reports vs ledger] --> DB
    PAYOUT[Payout batch\nmerchant balances → bank] --> DB
```

## 5. Deep dive A — idempotency, end to end

```mermaid
sequenceDiagram
    participant C as Client
    participant P as Payment svc
    participant DB as DB
    participant PSP as PSP
    C->>P: POST /payment-intents  Idempotency-Key K
    P->>DB: INSERT intent (idempotency_key=K) ON CONFLICT → return existing
    P->>PSP: charge(amount, idempotency_key=intent_id)
    Note over P,PSP: timeout / unknown outcome
    P->>DB: intent.status = PROCESSING
    P-->>C: 202 PROCESSING (poll or wait for push)
    C->>P: POST again with K (retry)
    P->>DB: found existing → return current status (no new charge)
    PSP-->>P: webhook payment.succeeded (event_id E)
    P->>DB: INSERT psp_events(E) ON CONFLICT skip, then intent SUCCEEDED (conditional on status)
```

- Three idempotency boundaries: client → us (`Idempotency-Key` stored with the intent); us → PSP (PSP's idempotency key = our `intent_id`, so a retried charge returns the original result); PSP → us (webhook `event_id` dedupe table).
- **Unknown outcome** (timeout after sending the charge) is the key case: do **not** retry blindly and do not mark failed. Mark `PROCESSING`, then resolve by (a) the webhook, or (b) a reconciliation poll `GET /charges?idempotency_key=` after N seconds. Never create a second charge with a new key.
- State transitions are conditional updates (`WHERE status='PROCESSING'`) so out-of-order webhooks (failed after succeeded) can't regress state; log ignored transitions.

## 6. Deep dive B — the double-entry ledger

- Every money movement is a **transaction** with ≥ 2 entries that sum to zero: pay-in of $100 → DEBIT `psp_receivable` 100, CREDIT `merchant:42` 97, CREDIT `platform_fees` 3. Refund → the reverse. Payout → DEBIT `merchant:42`, CREDIT `bank_clearing`.
- Entries are **append-only** (no updates, no deletes); corrections are new reversing transactions. This is the audit trail regulators and finance want.
- Balance = `SUM(credits) − SUM(debits)` per account. Cache it in `accounts.balance_cached` updated in the same DB transaction as the entries (conditional on `version`) — so a merchant's balance read is O(1) and still exact. Periodic job recomputes from entries and alerts on drift.
- Invariant checks: per-txn zero-sum (enforced at write), global sum by currency = 0, no negative merchant balances (or allowed with limits).
- Posting the ledger happens from the `payment.succeeded` event (outbox → consumer, idempotent by `txn_id = intent_id`), **not** from the API request path — the money moved when the PSP said so.

## 7. Deep dive C — reconciliation (the thing juniors forget)

- Daily: fetch the PSP's settlement/transaction report → compare every PSP transaction to our intents and ledger: missing on our side (webhook lost), missing on theirs (phantom), amount/fee mismatches, disputes.
- Discrepancies → a queue for automated fixes (replay the webhook, post the missing ledger txn) or a human review tool. Reconciliation is the backstop that makes "at-least-once + idempotency" trustworthy end to end.
- Payouts reconcile against bank statements the same way.

## 8. Other things to mention

- **PCI**: PSP-hosted fields / tokenization; we store only a token and last4; no PAN anywhere in logs.
- **Fraud**: a risk score call before charging (sync, with a timeout and a default); 3-D Secure flows → `REQUIRES_ACTION`.
- **Currency**: integer minor units; FX at a locked rate recorded on the txn.
- **Retries toward PSP**: exponential backoff, circuit breaker; a second PSP as failover for *new* intents only (never retry an unknown-outcome charge on another PSP).
- **Timeouts**: user-facing path returns `PROCESSING` fast; status via polling/SSE/webhook to the merchant.

## 9. Wrap-up

- Metrics: charge success rate, PSP latency/error rate, intents stuck in `PROCESSING` > 5 min (alert), webhook lag & duplicate rate, ledger drift (should be 0), reconciliation exceptions.
- Degradation: PSP down → accept intents, queue the charge (`PENDING_PSP`), inform the buyer; ledger poster down → events wait in Kafka; nothing is ever lost because every step is durable before the next.
- Availability vs consistency: **consistency wins** here; the system can be slower or say "processing", never wrong.

## Common follow-ups

- *Why not update balance directly instead of a ledger?* → no audit trail, no way to explain a balance or correct errors; double-entry is the industry standard.
- *Exactly-once?* → at-least-once everywhere + idempotency keys at every boundary + reconciliation.
- *Multi-region?* → a merchant's data pinned to a home region; cross-region strongly consistent DB if a global balance is truly needed; most don't.
- *Scale to 100k TPS?* → shard by merchant; ledger per shard; hot merchants (a huge marketplace) → sub-accounts/sharded balances summed on read.

## Level expectations

| Mid-level | Senior | Staff |
|---|---|---|
| API + DB + PSP call; idempotency key on the API; webhooks | Three idempotency boundaries, the unknown-outcome case, conditional state transitions, outbox, double-entry ledger with cached balances, reconciliation | Ledger invariants and correction model, PCI scope, PSP failover rules, multi-currency/FX, dispute flows, payout batching and bank reconciliation, regulatory audit needs |
