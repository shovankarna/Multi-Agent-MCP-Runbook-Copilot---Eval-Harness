---
doc_id: rb-redis-eviction-oom
service: redis
title: Redis OOM maxmemory limit and key eviction spike
severity: critical
version: 1
status: active
last_reviewed: 2026-01-20
---

## Symptoms
Redis returns `OOM command not allowed when used memory` on write operations such as SET, HSET, and LPUSH. Application logs show session write failures and authentication errors. Redis logs contain `REDIS_OOM_MAXMEMORY` markers. `used_memory` is at or above 95% of `maxmemory`, and `evicted_keys` is increasing rapidly, indicating un-TTLed session keys are consuming memory and triggering evictions.

## Diagnosis
1. Confirm memory pressure:
   `redis-cli INFO memory | grep -E "used_memory_human|maxmemory_human|evicted_keys|mem_fragmentation_ratio"`
   Threshold: `used_memory_human` >= 95% of `maxmemory_human` or `evicted_keys` rising > 100/sec.
2. Identify accumulating session keys:
   `redis-cli --scan --pattern 'sess:*' | wc -l`
   Look for high counts of keys without TTL.
3. Check eviction policy:
   `redis-cli CONFIG GET maxmemory-policy`
   If `noeviction`, writes fail immediately; if `allkeys-lru`, evictions spike.
4. Correlate with recent deploys or traffic increases that created sessions without expiry.

## Resolution
1. Immediate mitigation: increase `maxmemory` if node headroom exists:
   `redis-cli CONFIG SET maxmemory 5gb`
   `redis-cli CONFIG REWRITE`
2. Add TTL to existing session keys in batches:
   `redis-cli --scan --pattern 'sess:*' | head -5000 | xargs -I {} redis-cli EXPIRE {} 86400`
3. Ensure eviction policy allows safe reclamation:
   `redis-cli CONFIG SET maxmemory-policy allkeys-lru`
4. Restart Redis only if memory cannot be reclaimed and clients remain hard-failing:
   `systemctl restart redis`
5. Deploy application fix to set TTL on all session key writes.

## Escalation
Page on-call SRE (Severity: Critical) if `OOM command not allowed when used memory` persists after memory increase and key expiry. Engage the application team if session keys lack TTL due to a code regression. If Redis fails to restart or continues hitting `REDIS_OOM_MAXMEMORY` after restart, involve the platform team for node-level memory investigation.
