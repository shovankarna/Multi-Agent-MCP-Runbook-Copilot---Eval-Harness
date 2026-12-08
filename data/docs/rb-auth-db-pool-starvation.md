---
doc_id: rb-auth-db-pool-starvation
service: auth
title: Auth service Postgres connection pool starvation
severity: high
version: 1
status: active
last_reviewed: 2026-02-04
---

## Symptoms
- auth service `/oauth/token` latency climbs above 3s (p95/p99).
- Increased 504/503 errors on token issuance and refresh-token requests.
- Application logs contain `AUTH_DB_POOL_TIMEOUT` with `pool_acquire_timeout_ms=3000`.
- Postgres connection pool for auth is near 100% utilization with a growing acquire wait queue.
- `pg_stat_activity` shows many `idle in transaction` backends from auth, often tied to audit-write queries.

## Diagnosis
1. Confirm pool exhaustion in auth logs:
   `kubectl logs -l app=auth -c auth | grep "AUTH_DB_POOL_TIMEOUT"`
   Verify repeated `pool_acquire_timeout_ms=3000` across pods.
2. Inspect database state:
   `psql -h auth-db.internal -U auth_reader -c "SELECT state, count(*) FROM pg_stat_activity GROUP BY state;"`
   Expect a high count of `idle in transaction` sessions.
3. Correlate with slow audit writes:
   `kubectl logs -l app=audit-writer | grep "slow_write"` or check trace spans > 1s.
4. Root cause: refresh-token transactions hold Postgres connections while waiting on slow audit writes, starving the pool for new `/oauth/token` requests.

## Resolution
1. Immediate mitigation: restart auth to release stuck connections:
   `kubectl rollout restart deployment/auth -n production`
2. If latency persists, temporarily scale auth replicas:
   `kubectl scale deployment/auth --replicas=12 -n production`
3. Terminate long-running audit-write transactions:
   `psql -h auth-db.internal -U auth_admin -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE state='idle in transaction' AND query LIKE '%audit%' AND now() - query_start > interval '5 seconds';"`
4. Deploy config change to decouple audit writes from the token transaction (async outbox) or reduce audit-write timeout. Lower `pool_acquire_timeout_ms` from 3000 to 1000 to fail fast instead of queuing.
5. Monitor `/oauth/token` p95 latency and pool wait time until stable below 1s for 10 minutes.

## Escalation
- If pool starvation recurs after restart or latency remains above 3s for 15 minutes, page on-call SRE (severity: high).
- Engage the database team if `pg_stat_activity` shows persistent backend bloat or autovacuum delays.
- File follow-up to refactor the refresh-token audit path to asynchronous writes and review auth connection pool sizing.
