---
doc_id: rb-api-gateway-cors-preflight
service: api-gateway
title: API gateway CORS preflight 403 failures after route change
severity: low
version: 1
status: active
last_reviewed: 2026-01-11
---

## Symptoms
Browser OPTIONS preflight requests to api-gateway return HTTP 403 after the new route prefix was deployed. Responses are missing the Access-Control-Allow-Origin header, and browser consoles show CORS failures. Logs contain the marker GW_CORS_PREFLIGHT_403 with reason origin_not_allowed. Same-origin requests continue to succeed; only cross-origin clients are affected.

## Diagnosis
Confirm a recent route prefix change was deployed to api-gateway without a matching CORS allowlist entry. Check for the error marker:

kubectl logs -l app=api-gateway --since=1h | grep GW_CORS_PREFLIGHT_403

Inspect access logs for origin_not_allowed:

tail -f /var/log/api-gateway/access.log | grep origin_not_allowed

Verify the request Origin header is absent from allowed_origins for the new prefix in the CORS policy table. Alert threshold: preflight 403 rate above 5% over a 5-minute window.

## Resolution
Add the missing origin to the CORS allowlist for the affected route prefix:

apiVersion: gateway.example.com/v1
kind: CorsPolicy
metadata:
  name: api-gateway-new-prefix
spec:
  routePrefix: /new-prefix
  allowOrigins:
    - https://app.example.com
    - https://admin.example.com
  allowMethods: [OPTIONS, GET, POST]
  allowHeaders: [Content-Type, Authorization]
  maxAge: 86400

Apply and reload:

kubectl apply -f cors-policy.yaml
systemctl reload api-gateway

Verify the preflight:

curl -X OPTIONS -I -H "Origin: https://app.example.com" https://gateway.example.com/new-prefix/health

Expect HTTP 204 with Access-Control-Allow-Origin: https://app.example.com.

## Escalation
If 403s persist after reload, page the SRE on-call (severity low). Engage the platform team if the CorsPolicy CRD is rejected by the admission webhook. Roll back the new route prefix if customer-impacting preflight failures exceed 10% of traffic.
