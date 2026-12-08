---
doc_id: rb-cdn-waf-false-positive
service: cdn
title: CDN WAF rule false-positive 403 blocking legitimate API traffic
severity: high
version: 1
status: active
last_reviewed: 2026-01-29
---

## Symptoms
CDN edge returns HTTP 403 for legitimate POST /v1/search API requests containing valid JSON payloads. Clients receive "Forbidden" errors while origin logs show no corresponding inbound requests, indicating traffic is blocked at the edge. Edge access logs contain the marker `CDN_WAF_BLOCK_403` with `waf_rule_id=942100`. The cdn service 4xx error rate spikes and search success rate drops below the 99.5% SLO.

## Diagnosis
1. Search edge logs for the block marker:
   `grep "CDN_WAF_BLOCK_403" /var/log/cdn/edge-access.log | grep "waf_rule_id=942100" | head -20`
2. Confirm blocked requests target `/v1/search` and contain legitimate JSON search bodies, not SQLi/XSS patterns.
3. Verify WAF rule 942100 is the newly deployed OWASP SQLi/XSS rule and is currently in `block` mode.
4. Correlate rule deployment timestamp with the onset of 403 responses.

## Resolution
1. Immediately switch WAF rule 942100 to log-only mode to restore legitimate traffic:
   `cdn-waf-cli rule set --id 942100 --mode log-only --service cdn`
2. Verify the 403 rate on /v1/search returns to baseline (<0.1%) within 5 minutes.
3. Open a WAF tuning ticket to adjust rule 942100 for valid JSON search patterns; do not re-enable block mode until validated in staging.
4. Monitor edge logs for `CDN_WAF_BLOCK_403` with `waf_rule_id=942100` for 30 minutes post-change.

## Escalation
- If 403s persist after switching to log-only, escalate to CDN Platform on-call as severity high.
- If the CLI cannot set the rule to log-only, contact WAF vendor support to request emergency disable of rule ID 942100.
- Notify the API team and incident commander if search traffic remains degraded for more than 15 minutes.
