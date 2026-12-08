---
doc_id: rb-payments-timeouts
service: payments
title: Payment gateway upstream timeouts
severity: high
version: 2
status: active
last_reviewed: 2026-03-01
---

## Symptoms
- Elevated 504 Gateway Timeout responses from the payments service.
- Checkout requests hanging then failing with `PSP_UPSTREAM_TIMEOUT` in application logs.
- Upstream latency to primary acquirer PSP-A exceeding the v2 threshold of `upstream_timeout_ms=6000` (lowered from 10s).
- Increased failed payment authorization rates; secondary PSP-B traffic rising if `payments.psp_failover_enabled` is active.

## Diagnosis
1. Confirm the service and failure mode: payments service experiencing payment gateway upstream timeouts to PSP-A.
2. Verify recent config change: v2 lowered the timeout threshold from 10s to 6s.
3. Search logs for the exact error marker:
   `grep "PSP_UPSTREAM_TIMEOUT" /var/log/payments/payments.log | tail -n 50`
   Confirm entries contain `upstream_timeout_ms=6000`.
4. Check feature flag state for automatic failover:
   `curl -s http://payments-config.internal:8080/flags/payments.psp_failover_enabled`
   Expected value: `true`. If false, traffic will not fail over to PSP-B.
5. Review PSP-B health dashboard; if PSP-B is also degraded, failover will not restore payments.

## Resolution
1. If PSP-A is degraded and `payments.psp_failover_enabled` is true, traffic should automatically route to PSP-B. Monitor the acquirer traffic dashboard for the shift.
2. If failover did not trigger, manually enable the flag:
   `kubectl patch featureflag payments -p '{"spec":{"payments.psp_failover_enabled":true}}'`
3. Restart payments pods to pick up configuration if needed:
   `kubectl rollout restart deployment/payments -n payments`
4. If both PSP-A and PSP-B are unhealthy, page the on-call payments engineer and consider circuit-breaking all upstream acquirer traffic until providers recover.
5. Post-incident: evaluate raising the threshold back to 10s if 6s causes excessive failover during transient spikes.

## Escalation
- Severity: high. Page payments on-call immediately if error rate exceeds 5% for 5 minutes or `payments.psp_failover_enabled` is false during a PSP-A outage.
- Escalate to platform team if the feature flag or config service is unresponsive.
- Escalate to PSP-A or PSP-B NOC if upstream timeouts persist beyond 30 minutes after failover.
- Incident commander: SRE lead. Update status page after 15 minutes of sustained impact.
