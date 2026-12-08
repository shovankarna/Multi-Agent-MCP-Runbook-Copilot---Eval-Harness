---
doc_id: rb-postgres-disk-wal-full
service: postgres
title: Postgres WAL volume disk pressure and checkpoint stall
severity: critical
version: 1
status: active
last_reviewed: 2026-02-11
---

## Symptoms
Postgres is experiencing critical WAL volume disk pressure and checkpoint stalls. The pg_wal directory exceeds 90% disk utilization on the primary node. Application queries fail with read-only connection errors or connection refusals. Logs contain PG_WAL_DISK_FULL and inactive_replication_slot_retaining_wal markers. Checkpoint warnings appear in postgresql.log, and replication lag increases on standbys. New INSERT/UPDATE operations hang or timeout.

## Diagnosis
Confirm disk pressure:
df -h /var/lib/postgresql/pg_wal
# Expected: Use > 90%

Inspect recent logs for the exact markers:
grep "PG_WAL_DISK_FULL\|inactive_replication_slot_retaining_wal" /var/log/postgresql/postgresql.log

Identify the retaining replication slot:
psql -U postgres -c "SELECT slot_name, active, restart_lsn, safe_wal_size FROM pg_replication_slots;"
Look for a slot where active = false and restart_lsn is not advancing, matching inactive_replication_slot_retaining_wal. Verify pg_wal segment count is high and the oldest retained segment corresponds to that slot's restart_lsn.

## Resolution
Do NOT manually delete files under pg_wal; this causes corruption and requires a full resync.

Drop the orphaned replication slot:
psql -U postgres -c "SELECT pg_drop_replication_slot('<slot_name>');"

Force a checkpoint to allow WAL recycling:
psql -U postgres -c "CHECKPOINT;"

Monitor disk usage until pg_wal drops below 80%:
watch -n 10 df -h /var/lib/postgresql/pg_wal

If Postgres is unresponsive, restart gracefully:
systemctl restart postgresql

Verify new WAL segments are recycled and PG_WAL_DISK_FULL no longer appears in logs.

## Escalation
Escalate to the Database Platform on-call if:
- The replication slot name cannot be determined or pg_drop_replication_slot fails.
- Disk usage reaches 100% and Postgres enters read-only mode or crashes.
- Standby replication breaks after slot removal.

Page the SRE lead if primary is unavailable for more than 15 minutes. After resolution, create a ticket to review replication slot retention policies and add alerting for pg_wal > 85% and inactive slots older than 1 hour.
