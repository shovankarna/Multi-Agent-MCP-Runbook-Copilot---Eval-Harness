---
doc_id: rb-postgres-replication-lag
service: postgres
title: Postgres read replica WAL replication lag
severity: high
version: 1
status: active
last_reviewed: 2026-01-16
---

## Symptoms
*   Monitoring alerts trigger for `PG_REPLICATION_LAG_HIGH` on one or more read replicas.
*   The metric `wal_replay_lag_seconds` exceeds the 30s threshold.
*   Application users report stale data on read-only endpoints.
*   Replica CPU or Disk I/O spikes, specifically on the WAL replay process.

## Diagnosis
1.  **Check Replication Lag:**
    Run the following on the primary to identify lagging replicas:
    ```sql
    SELECT client_addr, replay_lag FROM pg_stat_replication;
    ```
2.  **Identify Conflict-Causing Queries:**
    Check for long-running queries on the replica that may be blocking WAL replay (hot_standby_feedback conflicts):
    ```sql
    SELECT pid, now() - xact_start AS duration, query 
    FROM pg_stat_activity 
    WHERE state != 'idle' AND backend_type = 'client backend' 
    ORDER BY duration DESC;
    ```
3.  **Inspect System Resources:**
    Check for I/O saturation on the replica's WAL volume:
    ```bash
    iostat -xz 1 5
    ```
4.  **Review Logs:**
    Search replica logs for "recovery conflict" or "WAL replay" errors.

## Resolution
1.  **Terminate Blocking Queries:**
    If a long-running analytical query is causing a conflict, kill the process on the replica:
    ```sql
    SELECT pg_terminate_backend(pid) 
    FROM pg_stat_activity 
    WHERE pid = <PID_FROM_DIAGNOSIS>;
    ```
2.  **Adjust Feedback Settings:**
    If conflicts are frequent, verify `hot_standby_feedback` is `on` on the replica to inform the primary not to vacuum rows still needed by the replica.
3.  **Scale I/O:**
    If `iostat` shows 100% utilization on the WAL disk, increase the IOPS provisioned for the replica storage volume.
4.  **Verify Recovery:**
    Monitor `wal_replay_lag_seconds` until it returns to <5s.

## Escalation
*   **Database Administrator (DBA):** If lag persists after killing long-running queries or if the primary is experiencing WAL archiving failures.
*   **Infrastructure Team:** If disk I/O saturation cannot be resolved via volume scaling.
*   **Product Team:** If specific analytical queries are consistently triggering lag, to discuss moving workloads to a dedicated reporting instance.
