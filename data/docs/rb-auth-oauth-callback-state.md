---
doc_id: rb-auth-oauth-callback-state
service: auth
title: OAuth2 SSO callback state mismatch errors
severity: medium
version: 1
status: active
last_reviewed: 2026-01-28
---

## Symptoms
Enterprise SSO logins fail at the OAuth2 callback endpoint with browser-visible `invalid_state_param` errors. The `auth` service returns HTTP 400 on `/oauth/callback` requests, and application logs contain `OAUTH_STATE_MISMATCH` markers. Failures cluster after multi-region load balancer failover or when Redis state cache entries expire. Users are redirected back from the IdP and immediately shown "Invalid state parameter" instead of completing sign-in.

## Diagnosis
1. Search `auth` service logs for the failure marker:
   `kubectl logs -l app=auth -c auth --tail=200 | grep OAUTH_STATE_MISMATCH`
2. Verify the OAuth state key exists in Redis and has not expired:
   `redis-cli GET oauth:state:<state_token>` returns nil or an expired TTL.
3. Confirm load balancer sticky sessions are off or unhealthy in the failing region:
   `curl -s http://lb-internal/metrics | grep lb_sticky_drop`
4. Correlate error timestamps with regional failover events or Redis eviction events (`maxmemory` policy evictions).
5. Confirm the `state` parameter in the authorization request matches the value stored in Redis before the callback; a mismatch means the load balancer routed the callback to a different region than the original authorization request.

## Resolution
1. Re-enable sticky sessions on the multi-region load balancer for the `auth` backend pool (cookie-based affinity, TTL 300s).
2. Increase the `auth` service OAuth state TTL from 300s to 900s in its ConfigMap (do not run `CONFIG SET` on Redis, as this TTL is set per key by the app):
   `kubectl set env deployment/auth -n auth-ns OAUTH_STATE_TTL_SECONDS=900`
3. If Redis is evicting keys, clear stale state entries:
   `redis-cli --scan --pattern 'oauth:state:*' | head -n 1000 | xargs redis-cli DEL`
4. Restart `auth` pods in the affected region to clear in-memory state caches:
   `kubectl rollout restart deployment/auth -n auth-ns`
5. Perform a test enterprise SSO login and confirm no `invalid_state_param` or `OAUTH_STATE_MISMATCH` appears.

## Escalation
Escalate to Platform SRE if `OAUTH_STATE_MISMATCH` persists after sticky session re-enablement and TTL increase, if Redis is evicting keys due to memory pressure across regions, or if load balancer failover recurs and state cannot be shared cross-region. Page on-call SRE, open SEV-2, and attach log samples containing `invalid_state_param` and `OAUTH_STATE_MISMATCH`.
