---
doc_id: rb-redis-cache-stampede
service: redis
title: Redis hot-key cache stampede after TTL expiry
severity: high
version: 1
status: active
last_reviewed: 2026-01-27
---

## Symptoms
Redis is experiencing a hot-key cache stampede after synchronized TTL expiry on catalog:* and feature_flag:* keys. A thundering herd of cache misses is hitting Postgres directly. Watch for:
- Postgres connection pool usage above 85% of max_connections
- Application logs containing REDIS_CACHE_STAMPEDE and hot_key_miss_storm
- Redis GET rate spikes followed by cache repopulation queries to Postgres
- P99 latency rising from ~15ms to over 2s; 5xx errors on /catalog and /flags
- Redis primary CPU saturation and cache hit ratio dropping below 60%

## Diagnosis
1. Search logs for the stampede markers:
   grep -E "REDIS_CACHE_STAMPEDE|hot_key_miss_storm" /var/log/app/*.log
2. Inspect Redis keyspace for hot keys:
   redis-cli INFO keyspace | grep -E "catalog|feature_flag"
3. Check TTL alignment on affected keys:
   redis-cli TTL catalog:popular:123
   Multiple keys returning identical TTL values confirm synchronized expiry.
4. Confirm Postgres load source:
   SELECT * FROM pg_stat_activity WHERE state = 'idle in transaction';
   Look for cache-repopulation queries from the application service.

## Resolution
1. Enable jittered TTL to desynchronize expiry:
   - Set cache.ttl.jitter.enabled=true; adds ±10–15% random jitter to new TTLs.
2. Implement singleflight locking for hot misses:
   - Before falling back to Postgres, acquire a short Redis lock (lock:<key>, 5s TTL).
   - Concurrent requests wait briefly or serve stale data instead of hitting the DB.
3. Manually warm critical keys:
   redis-cli SET catalog:popular:123 <payload> EX 3600
4. Monitor until Postgres connections fall below 70% and Redis hit ratio exceeds 85%.

## Escalation
- Page on-call DBA if Postgres connections exceed 95% of max_connections or 5xx rate stays above 5% for 5 minutes.
- If Redis primary is unresponsive, fail over to the replica and engage Platform SRE.
- Incident commander: SRE Lead. Update the status page after 15 minutes of sustained impact.
