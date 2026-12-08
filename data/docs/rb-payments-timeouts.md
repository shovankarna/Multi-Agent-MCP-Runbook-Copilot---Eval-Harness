---
doc_id: rb-payments-timeouts
service: payments
title: Payment gateway upstream timeouts
severity: high
version: 1
status: active
last_reviewed: 2026-01-15
---

## Symptoms
The `payments` service is experiencing a spike in HTTP 504 Gateway Timeout errors specifically on the `POST /v1/charges` endpoint. This is a synchronous failure affecting real-time card authorizations.

Key indicators include:
- Alert: `payments_api_5xx_rate_high` triggering on `/v1/charges`.
- Latency: P99 response times for charge requests hitting the 10s ceiling.
- Logs: Frequent occurrences of `POST /v1/charges 504` in the API gateway logs.

Note: This is distinct from asynchronous webhook failures; check that the errors are originating from the client-facing charge endpoint, not the `/v1/webhooks` listener.

## Diagnosis
Verify if the timeout is occurring at the application layer or the network edge.

1. **Search Logs:** Query the logging aggregator for the specific upstream timeout marker:
   `grep "PSP_UPSTREAM_TIMEOUT" /var/log/payments/app.log` or search for `upstream_timeout_ms=10000`.
2. **Check Metrics:** Review the `payments_upstream_request_duration_seconds` histogram. If the distribution is heavily skewed toward 10s, the external Payment Service Provider (PSP) is failing to respond within the configured timeout.
3. **Verify Scope:** Check if timeouts are isolated to a single PSP provider or affecting all payment methods.
4. **Network Trace:** Run a connectivity test to the PSP endpoint:
   `curl -v -X POST https://api.psp-provider.com/v1/auth`

## Resolution
1. **Failover:** If a secondary PSP is configured, trigger the circuit breaker to route traffic to the backup provider via the admin console:
   `kubectl exec -it payments-admin -- /bin/sh -c "set-psp-provider --primary=backup_psp"`
2. **Traffic Shedding:** If no backup exists, implement rate limiting on `/v1/charges` to prevent resource exhaustion (thread pool saturation) caused by hanging connections.
3. **Timeout Adjustment:** If the PSP has announced a temporary latency increase, increase the timeout to 15s via the dynamic config map (only if approved by Product):
   `kubectl edit configmap payments-config` -> `PSP_TIMEOUT_MS: 15000`

## Escalation
- **Internal:** Notify the `#payments-eng` and `#oncall-platform` channels.
- **External:** Open a high-priority ticket with the PSP Support Portal providing the `PSP_UPSTREAM_TIMEOUT` timestamps.
- **Management:** Escalate to the Head of Payments if the failure persists > 15 minutes, as this directly impacts revenue.
