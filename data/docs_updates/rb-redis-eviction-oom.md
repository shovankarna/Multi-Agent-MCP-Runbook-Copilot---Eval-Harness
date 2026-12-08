---
doc_id: rb-redis-eviction-oom
service: redis
title: Redis OOM maxmemory limit and key eviction spike
severity: critical
version: 2
status: active
last_reviewed: 2026-03-02
---

## Symptoms
Redis cache nodes log `REDIS_OOM_MAXMEMORY` as `used_memory` reaches the `maxmemory` ceiling. Under the `volatile-lfu` policy, the engine evicts expiring keys aggressively, but clients still see elevated latency, cache misses, and OOM write rejections. `INFO stats` shows `evicted_keys` climbing, while downstream services absorb increased database load from collapsing hit ratios.

## Diagnosis
Log into the affected Redis node and confirm the failure mode:
`redis-cli -h <node> -p 6379 INFO memory | grep -E "used_memory:|maxmemory:|mem_fragmentation_ratio:"`
`redis-cli -h <node> -p 6379 CONFIG GET maxmemory-policy`
Verify the policy is `volatile-lfu` (v2 standard, replacing `noeviction`). Search application and Redis logs for the exact marker `REDIS_OOM_MAXMEMORY`. Locate memory-heavy keys:
`redis-cli --bigkeys -h <node>`
`redis-cli MEMORY USAGE <large-key>`
Review `INFO stats` for `evicted_keys` and `expired_keys`. If few keys carry TTLs, `volatile-lfu` lacks eviction candidates and OOM persists despite eviction being enabled.

## Resolution
1. Delete or shorten TTLs on non-critical large keys found by `--bigkeys`.
2. If cluster headroom exists, raise the limit live:
   `redis-cli -h <node> CONFIG SET maxmemory <new-bytes>`
   `redis-cli -h <node> CONFIG REWRITE`
3. Ensure volatile keys carry appropriate TTLs so `volatile-lfu` has candidates to evict.
4. If pressure continues, scale vertically or re-shard the cache cluster.
5. Watch `evicted_keys` and `used_memory` for 15 minutes after the change.

## Escalation
Escalate to on-call SRE and the cache platform team if:
- `REDIS_OOM_MAXMEMORY` recurs after raising `maxmemory`.
- `volatile-lfu` cannot evict enough keys because most lack TTLs.
- The database backend overloads from cache stampede.
- `mem_fragmentation_ratio` exceeds 1.5.
Page the incident commander if user-facing traffic is degraded.
