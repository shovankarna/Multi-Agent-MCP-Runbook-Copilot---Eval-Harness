---
doc_id: rb-queue-worker-graceful-shutdown
service: queue-worker
title: Queue worker SIGTERM mid-job termination during deploy
severity: low
version: 1
status: active
last_reviewed: 2026-01-12
---

## Symptoms
queue-worker pods are terminated mid-job during rolling updates. Jobs remain stuck in the "processing" state and are not requeued. Application logs show WORKER_SIGTERM_ABORT immediately before process exit. The deployment controller logs graceful_drain_timeout after the 30-second termination grace period elapses. In-flight tasks are neither acknowledged nor rejected, causing message redelivery delays and duplicate processing risk.

## Diagnosis
1. Confirm the failure marker: `kubectl logs -l app=queue-worker | grep WORKER_SIGTERM_ABORT`
2. Inspect current termination grace period: `kubectl get deployment queue-worker -o yaml | grep terminationGracePeriodSeconds`
3. Check for stuck jobs: `redis-cli LLEN queue:processing` (or equivalent queue CLI)
4. Correlate restart times with deployment events: `kubectl rollout history deployment/queue-worker`
5. Root cause: SIGTERM is sent, graceful_drain_timeout expires at 30s, then SIGKILL terminates the worker before in-flight jobs complete.

## Resolution
1. Pause the rollout: `kubectl rollout pause deployment/queue-worker`
2. Patch the deployment to raise terminationGracePeriodSeconds to 120.
3. Update the worker config to set graceful_drain_timeout to 90 seconds.
4. Resume the rollout: `kubectl rollout resume deployment/queue-worker`
5. Requeue stuck jobs: `queue-cli requeue --state processing --service queue-worker`
6. Verify all workers reach READY and processing queue depth returns to zero.

## Escalation
Severity: low. Engage platform-infra on-call via PagerDuty only if more than 5% of jobs remain stuck for over 15 minutes, or if WORKER_SIGTERM_ABORT continues after the configuration change. If manual requeue fails, escalate to the queue infrastructure team.
