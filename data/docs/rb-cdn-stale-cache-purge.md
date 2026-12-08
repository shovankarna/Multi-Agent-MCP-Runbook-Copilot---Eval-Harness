---
doc_id: rb-cdn-stale-cache-purge
service: cdn
title: CDN stale asset served after deploy and purge lag
severity: medium
version: 1
status: active
last_reviewed: 2026-01-26
---

## Symptoms
- Users receive stale JS bundles or HTML pointing to missing hashed chunks after a deploy.
- Browser console shows 404s for chunk URLs that existed in the previous build.
- CDN edge logs contain `CDN_STALE_ASSET` markers on requests for recently deployed assets.
- Purge worker logs show `surrogate_purge_failed` errors.
- Origin `Cache-Control` headers carry `s-maxage` values longer than expected (e.g., > 86400s).

## Diagnosis
- Search edge logs for `CDN_STALE_ASSET` and correlate with deploy timestamps.
- Check purge job status: `kubectl get pods -n cdn-purge -l app=surrogate-purge` or review scheduler alerts for `surrogate_purge_failed`.
- Inspect headers: `curl -I https://cdn.example.com/assets/app.<hash>.js` and note `Age`, `Cache-Control`, `X-Cache`.
- Confirm `s-maxage` exceeds the intended TTL and that the cached asset hash differs from the deployed hash.

## Resolution
1. Issue an immediate surrogate-key purge: `cdn-cli purge --key deploy-<sha> --all-edges`.
2. If the purge job failed, restart the worker: `systemctl restart cdn-surrogate-purge` and re-run the purge.
3. Temporarily reduce origin `s-maxage` to 60s until a permanent config fix is deployed.
4. Verify with `curl -H "Cache-Control: no-cache" -I <URL>`; expect `Age: 0` and the new asset hash.
5. Watch edge logs until `CDN_STALE_ASSET` stops appearing for the affected paths.

## Escalation
- Page `cdn-oncall` if `surrogate_purge_failed` persists across multiple regions for more than 15 minutes.
- Escalate to severity high if stale assets break core site functionality.
- File a follow-up ticket to audit `s-maxage` defaults and improve purge idempotency.
