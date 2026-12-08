---
doc_id: rb-cdn-origin-502
service: cdn
title: CDN edge 502 origin unreachable and TLS SNI mismatch
severity: critical
version: 2
status: active
last_reviewed: 2026-03-04
---

## Symptoms
CDN edge nodes return HTTP 502 Bad Gateway for client requests destined to the origin pool. Edge access logs contain the marker `CDN_ORIGIN_502` alongside TLS handshake failures logged as `origin_tls_sni_mismatch`. The failure is concentrated in specific POPs where the origin-shield tier is active. Synthetic probes targeting `https://origin.example.com` report SSL certificate name mismatches and connection timeouts. User-facing impact includes failed asset fetches and partial page loads across web and mobile clients.

## Diagnosis
Confirm the scope by querying edge logs for the error markers:
`grep "CDN_ORIGIN_502" /var/log/cdn/edge/*.log | tail -n 50`
`grep "origin_tls_sni_mismatch" /var/log/cdn/origin-shield/*.log`

Verify the TLS SNI sent by the edge matches the origin certificate SAN:
`curl -v --resolve origin.example.com:443:<ORIGIN_IP> https://origin.example.com`

Check origin-shield health in the CDN control plane and confirm whether the primary origin pool is marked unhealthy. Compare the affected POP list against the multi-POP origin-shield deployment map. If only shield-enabled POPs are impacted, the issue is likely SNI header rewriting at the shield layer rather than origin connectivity.

## Resolution
1. Bypass origin-shield for affected POPs via the CDN API:
   `cdn-cli origin-shield bypass --pop <POP_CODE> --ttl 3600`
2. Correct the SNI mismatch by aligning the edge-to-origin SNI header with the origin certificate, or rotate the origin certificate to include the expected SNI.
3. Run automated synthetic probe verification against the primary origin pool from all affected POPs. Probes must return HTTP 200 with valid TLS for 5 consecutive minutes.
4. Re-enable the primary origin pool only after probe verification passes:
   `cdn-cli origin-pool enable --pool primary --confirm`
5. Monitor `CDN_ORIGIN_502` error rate; it should drop below 0.1% within 10 minutes.

## Escalation
If the 502 rate remains above 1% across more than 3 POPs after 30 minutes, page the CDN SRE on-call and escalate to the Platform Traffic team. If TLS certificate rotation is required and cannot be completed within the maintenance window, engage the Security team for emergency cert issuance.
