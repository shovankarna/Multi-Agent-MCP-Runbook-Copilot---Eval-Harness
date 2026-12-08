---
doc_id: rb-auth-legacy-session-cleanup
service: auth
title: Auth legacy session store manual flush workaround
severity: medium
version: 1
status: active
last_reviewed: 2024-03-10
---

## Symptoms
The `auth` service experiences intermittent 500 Internal Server Errors during user authentication and session validation. Monitoring dashboards will show a spike in request latency for the `/login` and `/verify` endpoints. 

Key indicators include:
- Application logs containing the error marker: `LEGACY_SESSION_TABLE_FULL`.
- Metrics showing `auth_session_cleanup_lag` exceeding 3600 seconds, indicating the background cleanup worker is unable to keep pace with session creation.
- Database CPU spikes on the legacy session store instance due to excessive index scanning.

## Diagnosis
Confirm that the issue is related to the legacy cookie-session table bloat rather than a JWT key rotation failure. 

1. Check the current session table count:
   `psql -c "SELECT count(*) FROM legacy_sessions;"`
2. Verify the cleanup lag via Prometheus/Grafana:
   `sum(auth_session_cleanup_lag) by (instance)`
3. Search logs for the specific failure mode:
   `kubectl logs -l app=auth | grep "LEGACY_SESSION_TABLE_FULL"`

If the table count exceeds 50 million rows and the cleanup lag is increasing, the legacy session store is bloated and requires a manual flush.

## Resolution
Perform a manual flush of expired sessions to reclaim space. **Warning:** Do not rotate JWT keys during this process as it may cause session collisions.

1. Execute the manual cleanup script to purge sessions older than 24 hours:
   `kubectl exec -it deploy/auth-admin -- /usr/bin/session-cleanup --force --older-than=24h`
2. If the table remains locked or unresponsive, perform a targeted truncate of the expired sessions partition:
   `psql -c "TRUNCATE TABLE legacy_sessions_expired;"`
3. Monitor the `auth_session_cleanup_lag` metric to ensure it returns to < 300 seconds.
4. Restart the `auth` service pods to clear local connection pools.

## Escalation
If the `LEGACY_SESSION_TABLE_FULL` error persists after a manual flush, or if the database enters a "Read-Only" state:
- Escalate to the **Database Reliability Team** via `#ops-db-support`.
- Notify the **Identity Team** if user logout rates spike unexpectedly.
- Reference incident ticket with the tag `legacy-session-bloat`.
