---
doc_id: rb-api-gateway-upstream-timeouts
service: api-gateway
title: API gateway 504 upstream request timeouts
severity: high
version: 1
status: active
last_reviewed: 2026-01-19
---

## Symptoms
- Clients receive intermittent HTTP 504 Gateway Timeout from api-gateway.
- Envoy access logs contain GW_UPSTREAM_TIMEOUT_504 and upstream_rq_timeout markers.
- Route-level 15s idle/response timeout is exceeded across multiple backend services.
- upstream_reset_before_response_started counter increases in Envoy stats.
- Error rate on /v1/payments and /v2/users exceeds 5% for 5 minutes.

## Diagnosis
1. Confirm timeout source:
   `kubectl logs -n gateway -l app=envoy | grep "GW_UPSTREAM_TIMEOUT_504" | head -50`
2. Verify route timeout config:
   `envoyctl config route --service api-gateway | grep -A5 "timeout"`
   Expected: 15s route-level idle/response timeout.
3. Check upstream reset marker:
   `grep "upstream_reset_before_response_started" /var/log/envoy/access.log | wc -l`
4. Identify affected backends:
   `kubectl get endpoints -n backend | grep -E "payment|user|catalog"`
5. Compare request_start_time vs upstream_response_time to rule out client-side slowness.

## Resolution
1. Temporary mitigation: raise route timeout if safe:
   `envoyctl route update --service api-gateway --route /v1/* --timeout 30s`
   Revert to 15s after incident.
2. Restart stuck Envoy proxies:
   `kubectl rollout restart deployment/envoy -n gateway`
3. Scale backend services if CPU > 80% or queue depth > 100:
   `kubectl scale deployment payment-svc -n backend --replicas 6`
4. Monitor for 10 minutes; confirm GW_UPSTREAM_TIMEOUT_504 count drops to zero.

## Escalation
- If 504s persist > 15 minutes after timeout adjustment, page SRE on-call (#infra-oncall).
- If upstream_reset_before_response_started spikes correlate with backend crashes, escalate to backend team lead.
- If customer-facing error rate > 10%, declare SEV-1 and notify incident commander.
