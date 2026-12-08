---
doc_id: rb-postgres-deadlock-burst
service: postgres
title: Postgres transaction deadlock burst on orders table
severity: high
version: 1
status: active
last_reviewed: 2026-01-29
---

## Symptoms
Checkout API returns 503/504 errors and batch settlement updater jobs fail with transaction aborts. Postgres logs contain PG_DEADLOCK_40P01 with "deadlock detected" on the orders table. pg_stat_activity shows multiple active backends stuck in `<IDLE> in transaction` or running UPDATE/DELETE against orders. Connection pool usage exceeds 85% and average transaction latency spikes above 2s.

## Diagnosis
1. Confirm the error marker in logs:
   `grep "PG_DEADLOCK_40P01\|deadlock detected" /var/log/postgresql/postgresql.log`
2. Identify contending sessions:
   `SELECT pid, usename, application_name, state, query FROM pg_stat_activity WHERE query LIKE '%orders%' AND state <> 'idle';`
3. Verify lock-order inversion: batch settlement updater acquires row locks on orders then order_items, while checkout API locks order_items then orders, causing SQLSTATE 40P01 deadlocks.
4. Inspect conflicting locks:
   `SELECT * FROM pg_locks WHERE relation = 'orders'::regclass AND mode NOT IN ('AccessShareLock','RowShareLock');`

## Resolution
Terminate blocking backends to break the deadlock cycle:
`SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE query LIKE '%orders%' AND state = 'active' AND pid <> pg_backend_pid();`
Restart checkout API and batch settlement updater pods to release orphaned transactions. Deploy the lock-ordering patch so both services acquire locks in the same order: orders first, then order_items. Monitor deadlock rate; target is fewer than 1 deadlock per minute for 15 minutes before declaring stable.

## Escalation
Page the on-call DBA if deadlocks continue for more than 30 minutes after applying the fix (Severity: High). Escalate to Platform SRE lead if checkout API error rate exceeds 5% or the orders table becomes unresponsive. Consider failing over to a read replica only if the primary remains wedged after backend termination.
