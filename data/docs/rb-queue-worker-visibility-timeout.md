---
doc_id: rb-queue-worker-visibility-timeout
service: queue-worker
title: Queue worker visibility timeout expiry causing duplicate jobs
severity: medium
version: 1
status: active
last_reviewed: 2026-01-17
---

## Symptoms
queue-worker jobs exceeding 60 seconds are redelivered to a second worker while the first worker is still processing them, causing duplicate job execution. Downstream side effects include duplicate emails, double charges, and idempotency violations. Application logs contain WORKER_VISIBILITY_EXPIRED and duplicate_lease_redelivery markers. Worker CPU and memory typically appear normal because the failure is lease expiry, not a worker crash. Queue depth may remain stable while job completion metrics show duplicated job IDs.

## Diagnosis
1. Confirm log markers:
   grep "WORKER_VISIBILITY_EXPIRED" /var/log/queue-worker/*.log | tail -n 50
   grep "duplicate_lease_redelivery" /var/log/queue-worker/*.log | tail -n 50
2. Verify the visibility timeout setting (default 60s):
   kubectl get configmap queue-worker-config -o yaml | grep visibility_timeout
3. Identify long-running jobs:
   SELECT job_id, started_at, NOW() - started_at AS runtime FROM job_runs WHERE status='running' AND NOW() - started_at > interval '60 seconds';
4. Correlate redelivery timestamps with job start times to confirm the lease expired before job completion.

## Resolution
1. Enable heartbeat lease extension in queue-worker:
   - Set ENABLE_LEASE_HEARTBEAT=true in the worker deployment.
   - Set LEASE_HEARTBEAT_INTERVAL=15s, well under the 60s visibility timeout.
   - Example:
     kubectl patch deployment queue-worker --type='json' -p='[{"op":"replace","path":"/spec/template/spec/containers/0/env","value":[{"name":"ENABLE_LEASE_HEARTBEAT","value":"true"},{"name":"LEASE_HEARTBEAT_INTERVAL","value":"15s"}]}]'
2. Restart queue-worker pods:
   kubectl rollout restart deployment queue-worker
3. Verify heartbeats:
   kubectl logs -l app=queue-worker | grep "lease_heartbeat_extended"
4. Immediate mitigation: raise visibility timeout to 300s for long-running job types:
   kubectl patch configmap queue-worker-config --type merge -p '{"data":{"visibility_timeout_long_jobs":"300"}}'

## Escalation
- If duplicate execution persists after enabling heartbeats, escalate to SRE on-call (severity medium).
- If downstream systems report financial or data integrity impact, escalate to severity high and engage the platform team.
- Contact the queue infrastructure team if the message broker does not support lease extension or heartbeat renewal.
