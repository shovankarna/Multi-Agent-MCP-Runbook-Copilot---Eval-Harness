---
doc_id: rb-auth-jwt-key-rotation
service: auth
title: Auth JWT signing key rotation verification failures
severity: critical
version: 1
status: active
last_reviewed: 2026-02-12
---

## Symptoms
Auth service returns a spike in HTTP 401 Unauthorized responses after the JWT signing key rotation. API clients and downstream services report token validation failures. Application logs contain the markers `JWT_KID_NOT_FOUND` and `kid=key-2026-02 verification failed`. The new signing key (`key-2026-02`) is present in the JWKS endpoint, but consumers cannot resolve it because their cached JWKS document predates the rotation and has exceeded the intended overlap window.

## Diagnosis
Confirm the rotation timeline and JWKS contents:
- `curl -s https://auth.internal/.well-known/jwks.json | jq '.keys[] | .kid'` should list both `key-2026-01` and `key-2026-02`.
- Check downstream service logs for `kid=key-2026-02 verification failed` to isolate which consumers still lack the new key.
- Verify JWKS cache TTL in downstream services; if it exceeds the 24-hour overlap window, stale caches will reject the new kid.
- Check `JWT_KID_NOT_FOUND` error rate in the auth service dashboard; baseline is <0.1%, current threshold is >5% for 5 minutes.
- Do NOT flush all Redis sessions. Session data is unrelated to JWKS caching and flushing will force mass re-authentication across the user base.

## Resolution
1. Republish the previous signing key (`key-2026-01`) to the JWKS endpoint immediately to extend the overlap window.
2. Invalidate only the JWKS cache in affected downstream services, e.g. `redis-cli DEL jwks:cache:<service>` or restart the specific deployment: `kubectl rollout restart deployment/<downstream-service>`.
3. Verify `kid=key-2026-02` is now cached downstream by calling the JWKS endpoint from a consumer pod.
4. Monitor 401 rate until it drops below 1% for 15 minutes.
5. Remove `key-2026-01` after 48 hours once all consumers have rotated caches.

## Escalation
Page the auth on-call engineer if the 401 rate remains above 5% for 10 minutes after resolution steps. Engage the platform team if downstream JWKS caches cannot be invalidated selectively. Roll back the JWT signing key rotation to `key-2026-01` if user impact persists beyond 30 minutes.
