---
doc_id: rb-postgres-replication-lag
service: postgres
title: Postgres read replica WAL replication lag
severity: high
version: 2
status: active
last_reviewed: 2026-03-03
---

## Symptoms
- Alert `PG_REPLICATION_LAG_HIGH` firing for postgres read replicas.
- `wal_replay_lag_seconds` exceeding 15s on standby nodes (v2 threshold, lowered from 30s).
- Read replica queries returning stale data or timing out; elevated read latency on replica endpoints.
- Primary write throughput unaffected, but replication slots retaining WAL and disk usage growing on the primary.

## Diagnosis
1. Confirm replication status from the primary:
   `SELECT application_name, state, sent_lsn, replay_lsn, pg_wal_lsn_diff(sent_lsn, replay_lsn) AS lag_bytes FROM pg_stat_replication;`
2. Measure replica replay lag directly:
   `SELECT EXTRACT(EPOCH FROM (now() - pg_last_xact_replay_timestamp())) AS wal_replay_lag_seconds;`
3. Verify `wal_replay_lag_seconds > 15` and identify the lagging replica by hostname or application_name.
4. Find long-running transactions on the replica that may block replay:
   `SELECT pid, state, query, now() - xact_start AS xact_duration FROM pg_stat_activity WHERE datname IS NOT NULL ORDER BY xact_duration DESC LIMIT 10;`
5. Inspect replication slots for inactive or retained slots:
   `SELECT slot_name, active, restart_lsn, confirmed_flush_lsn FROM pg_replication_slots;`

## Resolution
1. If `wal_replay_lag_seconds > 15`, execute the automated read-pool drain (v2): drain the replica from the load balancer, reject new connections, and allow in-flight queries to complete.
2. Terminate only idle-in-transaction backends holding replay if they exceed 5 minutes:
   `SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE state = 'idle in transaction' AND xact_start < now() - interval '5 minutes';`
   Guardrail: never terminate `walreceiver` or `startup` processes; obtain SRE lead approval before running `pg_terminate_backend` on active user queries.
3. If lag persists after terminating blockers, restart postgres on the replica:
   `systemctl restart postgresql`
4. Monitor `wal_replay_lag_seconds` until it remains below 5s for 10 minutes, then re-add the replica to the read pool.
5. If the replica cannot catch up, provision a new read replica and shift read traffic away from the lagging node.

## Escalation
- Page the on-call DBA if `wal_replay_lag_seconds > 60` for 10 minutes or the entire read pool is drained.
- Escalate to infrastructure if primary disk I/O or WAL archiving is saturated and preventing catch-up.
- Declare SEV-1 if customer-facing read consistency is impacted for more than 15 minutes.
