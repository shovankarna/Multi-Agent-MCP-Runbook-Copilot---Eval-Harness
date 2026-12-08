---
doc_id: rb-payments-idempotency-retry-storm
service: payments
title: Payments idempotency key conflict and retry storm
severity: critical
version: 1
status: active
last_reviewed: 2026-02-01
---

## Symptoms
Payments service experiences a burst of HTTP 409 duplicate_idempotency_key and HTTP 429 responses from mobile clients. Clients are retrying failed payment requests without reusing the Idempotency-Key header, or multiple requests collide on the same Redis idempotency lock. Symptoms include elevated 4xx error rates (>100/min), increased API latency (p99 > 2s), and potential duplicate charge risk if retries bypass the lock. Logs show IDEMPOTENCY_LOCK_CONTENTION spikes in payments-api pods. Downstream fraud and ledger services may receive partial or duplicated events.

## Diagnosis
Confirm the failure mode in payments by searching recent logs:

grep "IDEMPOTENCY_LOCK_CONTENTION" /var/log/payments/api.log | tail -n 50
grep "HTTP 409 duplicate_idempotency_key" /var/log/payments/api.log | wc -l

Check Redis lock state:

redis-cli --scan --pattern 'idempotency:lock:*' | head -n 20
redis-cli TTL idempotency:lock:<key>

Verify client headers are missing or regenerated per retry. If 409 count exceeds 50/min for 5 minutes or Redis lock contention exceeds 80% of idempotency requests, declare an active retry storm.

## Resolution
1. Enable idempotency-key enforcement at the API gateway; reject requests missing the header with HTTP 400.
2. Apply client-side exponential backoff guidance via the Retry-After header; cap retries at 3 attempts.
3. Flush stale Redis locks only if no payment is in flight:

redis-cli DEL idempotency:lock:<affected_key>

4. Scale payments-api pods if CPU > 70% due to lock polling.
5. Monitor for duplicate charges in the ledger table; if detected, pause retries and initiate refund reconciliation.

## Escalation
Escalate to payments on-call and platform SRE if:
- Duplicate charges are confirmed in the ledger.
- 409/429 burst persists > 5 minutes after mitigation.
- Redis is unreachable or lock TTL cannot be extended.

Contact finance/fraud operations for charge reversal review. Severity: critical.
