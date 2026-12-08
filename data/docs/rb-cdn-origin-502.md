---
doc_id: rb-cdn-origin-502
service: cdn
title: CDN edge 502 origin unreachable and TLS SNI mismatch
severity: critical
version: 1
status: active
last_reviewed: 2026-02-06
---

## Symptoms
End users receive HTTP 502 Bad Gateway responses from CDN edge POPs. The cdn origin shield logs contain CDN_ORIGIN_502 entries paired with origin_tls_sni_mismatch markers. Origin health checks flap between healthy and unhealthy, and TLS handshakes to the origin fail because the SNI name sent by the shield does not match the origin certificate SANs. Impact may be isolated to a single shield node or spread across multiple POPs.

## Diagnosis
1. Confirm edge-to-origin failures:
   `grep "CDN_ORIGIN_502" /var/log/cdn/origin-shield.log | tail -n 50`
2. Verify the TLS SNI mismatch marker:
   `grep "origin_tls_sni_mismatch" /var/log/cdn/origin-shield.log`
3. Test origin health endpoint directly:
   `curl -I https://origin.internal.example.com/healthz`
   Expect HTTP/2 200. A TLS error indicates SNI or certificate mismatch.
4. Inspect the shield TLS profile:
   `cat /etc/cdn/shield/tls-profile.yaml | grep -A5 sni`
5. Compare the configured SNI against the origin certificate subject alternative names.

## Resolution
1. Correct the SNI mismatch by patching the shield TLS configmap:
   `kubectl patch configmap cdn-shield-tls -n cdn --type merge -p '{"data":{"sni":"origin.internal.example.com"}}'`
   Reload the origin shield:
   `systemctl reload cdn-origin-shield`
2. If health checks continue flapping, raise the failure threshold:
   `kubectl patch cdnorigin origin-shield -n cdn --type merge -p '{"spec":{"healthCheck":{"failureThreshold":3,"interval":"10s"}}}'`
3. If the origin certificate is invalid, drain and re-add the affected shield node:
   `kubectl cordon node cdn-shield-03 && kubectl drain node cdn-shield-03 --ignore-daemonsets`
4. Verify recovery for 5 minutes:
   `curl -v --resolve origin.internal.example.com:443:<origin-ip> https://origin.internal.example.com/healthz`
   Confirm CDN_ORIGIN_502 and origin_tls_sni_mismatch no longer appear.

## Escalation
Page the SRE on-call if the 502 rate exceeds 5% for 10 minutes across more than two POPs. Engage the platform TLS team when origin certificate rotation is required. Contact the CDN vendor if edge nodes keep returning 502 after shield configuration is corrected. Severity is critical; update the status page after 15 minutes of sustained user impact.
