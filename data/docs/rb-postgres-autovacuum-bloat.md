---
doc_id: rb-postgres-autovacuum-bloat
service: postgres
title: Postgres table bloat and transaction ID wraparound warning
severity: critical
version: 1
status: active
last_reviewed: 2026-02-09
---

## Symptoms
Postgres service exhibits table bloat on the high-churn `events` table. Queries against `events` show elevated latency and bloated sequential scans caused by accumulated dead tuples. Logs contain `PG_XID_WRAPAROUND_WARN`, indicating approaching transaction ID wraparound. The `autovacuum_lag_tuples` metric exceeds the critical threshold (default 1,000,000 dead tuples). `pg_stat_activity` shows multiple `idle in transaction` sessions holding snapshots that block dead tuple cleanup. Disk usage grows steadily despite stable row counts.

## Diagnosis
Identify blocker sessions:
```sql
SELECT pid, state, xact_start, query
FROM pg_stat_activity
WHERE state = 'idle in transaction'
  AND xact_start < now() - interval '15 minutes';
```
Inspect table bloat:
```sql
SELECT relname, n_dead_tup, last_autovacuum, autovacuum_count
FROM pg_stat_user_tables
WHERE relname = 'events';
```
Confirm the log marker:
```
grep "PG_XID_WRAPAROUND_WARN" /var/log/postgresql/postgresql.log
```
Verify `autovacuum_lag_tuples` in monitoring. If dead tuples exceed `autovacuum_vacuum_scale_factor * reltuples + autovacuum_vacuum_threshold`, autovacuum cannot keep pace with churn.

## Resolution
Terminate idle-in-transaction blockers:
```sql
SELECT pg_terminate_backend(pid)
FROM pg_stat_activity
WHERE state = 'idle in transaction'
  AND pid <> pg_backend_pid();
```
Run manual vacuum:
```sql
VACUUM (ANALYZE) events;
```
If bloat is severe and an exclusive lock is acceptable, schedule `VACUUM FULL events;` during a maintenance window. Tune autovacuum for the table:
```sql
ALTER TABLE events SET (autovacuum_vacuum_scale_factor = 0.05, autovacuum_vacuum_threshold = 50000);
```
Reload config (`SELECT pg_reload_conf();`) and monitor `autovacuum_lag_tuples` until it returns below threshold.

## Escalation
Page the database on-call immediately if `PG_XID_WRAPAROUND_WARN` appears with fewer than 1 million transactions remaining before wraparound, or if `VACUUM FULL` is required on a multi-terabyte table. Engage platform engineering if autovacuum workers are saturated cluster-wide (`autovacuum_max_workers` exhausted). Do not allow the instance to approach transaction ID wraparound; force a controlled failover to a standby if cleanup cannot complete in time.
