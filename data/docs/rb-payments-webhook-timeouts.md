---
doc_id: rb-payments-webhook-timeouts
service: payments
title: Payment webhook delivery timeouts and backoff
severity: medium
version: 1
status: active
last_reviewed: 2026-01-18
---

## Symptoms
Outbound merchant webhook callbacks from the payments service time out after 5s. This is not a card charge timeout; card authorizations continue normally. Clients see 504 errors on merchant_callback endpoints. Logs contain WEBHOOK_DELIVERY_TIMEOUT and merchant_callback_504 markers. The webhook_dispatcher worker queue shows elevated lag, and the circuit breaker may be open or half-open.

## Diagnosis
1. Confirm webhooks are isolated: card charge latency is normal while webhook delivery fails.
   `kubectl logs -l app=payments-webhook-dispatcher | grep "WEBHOOK_DELIVERY_TIMEOUT" | tail -n 50`
2. Check webhook_dispatcher consumer lag. Threshold: pending >1000 indicates backlog.
   `redis-cli XLEN webhook_dispatcher:pending`
3. Inspect circuit breaker state. Look for "open" or "half_open".
   `curl -s http://payments-webhook-dispatcher:8080/health/circuit-breaker | jq '.state'`
4. Identify affected merchants via merchant_callback_504 in access logs.
   `grep "merchant_callback_504" /var/log/payments/access.log | awk '{print $7}' | sort | uniq -c | sort -rn | head -n 10`
5. Determine if failures are global or merchant-specific.

## Resolution
1. Scale webhook_dispatcher if lag is high:
   `kubectl scale deployment payments-webhook-dispatcher --replicas=6`
2. Reset the circuit breaker if it remains open after cooldown:
   `curl -X POST http://payments-webhook-dispatcher:8080/admin/circuit-breaker/reset`
3. Temporarily raise outbound webhook timeout to 10s if merchant endpoints are slow but reachable; update ConfigMap and rollout restart.
4. Only if stale test/expired callbacks are confirmed unrecoverable (after archiving payloads), clear or trim `webhook_dispatcher:dlq`:
   `kubectl exec -it deploy/payments-webhook-dispatcher -- redis-cli LRANGE webhook_dispatcher:dlq 0 10`
5. Monitor until WEBHOOK_DELIVERY_TIMEOUT <5/min and worker lag <100.

## Escalation
Escalate to Payments Platform on-call if the circuit breaker will not reset, worker lag exceeds 5000 after scaling, or merchant_callback_504 errors persist beyond 30 minutes across multiple merchants. Contact the merchant partner if failures are isolated to one callback URL returning 504. Page the SRE lead if card charge latency also degrades; that scenario is outside this runbook.
