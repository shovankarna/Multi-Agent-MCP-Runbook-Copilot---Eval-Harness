---
doc_id: rb-cdn-cache-hit-ratio-drop
service: cdn
title: CDN cache hit ratio drop and origin bandwidth surge
severity: high
version: 1
status: active
last_reviewed: 2026-02-03
---

## Symptoms
CDN cache hit ratio for `cdn` has fallen from the 92% baseline to approximately 35%, triggering the `CDN_HIT_RATIO_DROP` alert. Origin bandwidth has surged roughly 3x normal, and edge-to-origin latency is increasing as the origin saturates. End users report slower asset delivery, and origin HTTP 503 errors are appearing under load. The failure mode is cache key busting caused by unique `utm_*` query parameters being included in the cache key.

## Diagnosis
1. Confirm the alert in the CDN dashboard: hit ratio < 50% for the past 15 minutes.
2. Search edge logs for `cache_key_utm_bust`:
   `grep "cache_key_utm_bust" /var/log/cdn/edge/*.log | head -50`
3. Verify that request URLs contain `utm_source`, `utm_medium`, `utm_campaign`, or similar parameters and that each unique value generates a separate cache object.
4. Correlate the drop timestamp with the marketing campaign launch.
5. Run a sample request to confirm cache miss behavior:
   `curl -I https://cdn.example.com/assets/app.js?utm_source=email`
   Look for `X-Cache: MISS` and `Age: 0`.

## Resolution
1. Deploy an edge configuration change to strip `utm_*` query parameters before cache key computation:
   `cdn config update --strip-query-params "utm_*" --cache-key-normalization`
2. Purge affected objects if stale variants are already cached:
   `cdn purge --url-regex ".*utm_.*"`
3. Monitor hit ratio; it should recover to >90% within 10 minutes.
4. Long-term: work with marketing to append UTM parameters after the fragment identifier (`#`) or use server-side attribution so they are not part of the cache key.

## Escalation
Escalate to the CDN vendor and page the SRE on-call if:
- Hit ratio remains below 70% 30 minutes after the configuration change.
- Origin bandwidth exceeds 80% of provisioned capacity or origin returns sustained 5xx.
- Rollback of the edge config does not stabilize traffic.
Provide the `CDN_HIT_RATIO_DROP` and `cache_key_utm_bust` markers when opening the ticket.
