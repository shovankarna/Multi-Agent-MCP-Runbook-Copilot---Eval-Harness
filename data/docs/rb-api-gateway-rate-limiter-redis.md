---
doc_id: rb-api-gateway-rate-limiter-redis
service: api-gateway
title: API gateway distributed rate limiter fail-open errors
severity: medium
version: 1
status: active
last_reviewed: 2026-01-25
---

## Symptoms
The `api-gateway` service is experiencing instability in its distributed rate limiting mechanism. Monitoring alerts will trigger based on the following:
- Spike in `5xx` or `429` error rates for authenticated endpoints.
- High volume of `RATELIMIT_REDIS_ERR` markers in the application logs.
- Prometheus alerts for `gateway_rate_limit_fail_open_total` increasing, indicating that the gateway is bypassing rate limits to maintain availability.
- Increased p99 latency for all API requests due to Redis blocking calls.

## Diagnosis
Verify if the Redis cluster is experiencing latency spikes or resource exhaustion:
1. Check Redis CPU and memory utilization via the cloud console or `redis-cli info`.
2. Search logs for the specific timeout marker:
   `kubectl logs -l app=api-gateway | grep "rate_limit_script_timeout"`
3. Run a latency check from a gateway pod to the Redis endpoint:
   `redis-cli --latency -h <redis-endpoint>`
4. Confirm if the Lua script is blocking the event loop by checking the `slowlog` on the Redis instance:
   `redis-cli slowlog get 10`

If `rate_limit_script_timeout` is present and Redis latency is >100ms, the token-bucket Lua script is failing to execute within the gateway's configured timeout window.

## Resolution
1. **Immediate Mitigation**: If the gateway is failing-closed (returning 429s), toggle the `RATE_LIMIT_FAIL_OPEN` feature flag to `true` via the config map to prioritize availability over limit enforcement.
2. **Redis Scaling**: If CPU is >80%, scale the Redis cluster vertically or add read replicas if the script allows for distributed reads.
3. **Flush Stale Keys**: If a specific key is causing a hotspot, identify and delete it:
   `redis-cli --scan --pattern "rl:user:*" | xargs redis-cli del`
4. **Restart Gateway**: Perform a rolling restart of the `api-gateway` pods to clear any hung connection pools.

## Escalation
Escalate to the following teams if resolution fails:
- **Infrastructure Team**: If Redis cluster is unresponsive or experiencing hardware failure.
- **Backend Engineering**: If the Lua script logic is causing O(N) complexity spikes.
- **On-call Lead**: If `FAIL_OPEN` mode results in a downstream service outage due to traffic surges.
