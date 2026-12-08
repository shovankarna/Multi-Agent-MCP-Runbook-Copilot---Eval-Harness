---
doc_id: rb-postgres-connection-pool-exhaustion
service: postgres
title: Postgres max_connections and PgBouncer pool exhaustion
severity: critical
version: 1
status: active
last_reviewed: 2026-02-05
---

## Symptoms
Clients receive database errors containing "remaining connection slots are reserved for non-replication superuser connections". The postgres service reports `pg_stat_activity` rows at or near `PG_MAX_CONNECTIONS` (e.g., 200/200). PgBouncer admin console shows `cl_waiting` backlog increasing with average wait above 500ms. Application latency spikes and HTTP 503s rise across read/write paths.

## Diagnosis
Run against the primary postgres node:
`psql -c "SHOW max_connections;"` — confirm the `PG_MAX_CONNECTIONS` limit.
`psql -c "SELECT state, count(*) FROM pg_stat_activity GROUP BY state;"` — look for `idle in transaction` or `active` spikes.
`psql -c "SELECT pid, usename, application_name, state, now() - state_change AS idle_for FROM pg_stat_activity WHERE state != 'active' ORDER BY idle_for DESC LIMIT 20;"`
Check PgBouncer: `SHOW POOLS;` and `SHOW STATS;` — verify `cl_waiting` > 0 and rising. Correlate with recent deploys, connection pool misconfigurations, or long-running ETL jobs holding sessions open.

## Resolution
Terminate stuck backends:
`psql -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE state = 'idle in transaction' AND now() - state_change > interval '5 minutes';"`
If PgBouncer is saturated, run `RELOAD;` or restart pgbouncer to clear `cl_waiting`. Temporarily raise `default_pool_size`/`reserve_pool_size` only if postgres headroom exists below `PG_MAX_CONNECTIONS`.
Do not permanently raise `max_connections` without capacity review; instead enforce application connection limits, enable statement timeouts, and route read traffic to replicas. Monitor until `pg_stat_activity` count stays below 80% of `PG_MAX_CONNECTIONS`.

## Escalation
Page the on-call DBA immediately if the error persists > 10 minutes or recurs after restart (severity: critical). Engage platform engineering if `PG_MAX_CONNECTIONS` is a hard kernel/shared-memory limit requiring instance resize. Post-incident, file a ticket to fix connection leaks and add alerts: `pg_stat_activity` count > 80% `PG_MAX_CONNECTIONS` or PgBouncer `cl_waiting` > 10 for 5 minutes.
