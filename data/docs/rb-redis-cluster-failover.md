---
doc_id: rb-redis-cluster-failover
service: redis
title: Redis Sentinel primary failover and read-only replica errors
severity: high
version: 1
status: active
last_reviewed: 2026-02-06
---

## Symptoms
Application clients return `READONLY You can't write against a read only replica` on write operations. Application logs show `REDIS_READONLY_ERR` markers correlated with Redis Sentinel promotion events. Write throughput drops to near zero while reads may still succeed. The service `redis` is in a split-brain state where client pools cache the old primary IP, now demoted to a read-only replica.

## Diagnosis
1. Check Sentinel state:
   redis-cli -p 26379 SENTINEL masters
   Confirm `redis-master` has a new `ip`/`port` and `failover-state` is not `failover-in-progress`.
2. Inspect the old endpoint:
   redis-cli -h <old-primary-ip> -p 6379 INFO replication | grep role
   Expect `role:slave`.
3. Match `REDIS_READONLY_ERR` and `READONLY You can't write against a read only replica` timestamps in app logs to Sentinel failover logs.
4. Confirm DNS or connection pool has not refreshed to the new primary.

## Resolution
1. Drain or restart application Redis connection pools to clear stale cached connections.
2. Point service discovery/DNS at the Sentinel-confirmed new primary IP.
3. Verify write path:
   redis-cli -h <new-primary-ip> -p 6379 SET sentinel-check ok
   redis-cli -h <new-primary-ip> -p 6379 GET sentinel-check
4. Watch error logs; `REDIS_READONLY_ERR` should reach zero within 5 minutes.
5. If failover stalled, force it:
   redis-cli -p 26379 SENTINEL failover mymaster

## Escalation
Page on-call SRE if writes fail for >15 minutes or Sentinel stays in `failover-in-progress` for >10 minutes. Contact platform team if DNS/service discovery cannot be updated. Service: redis. Failure mode: stale client pool targeting read-only replica after Sentinel primary failover. Severity: high.
