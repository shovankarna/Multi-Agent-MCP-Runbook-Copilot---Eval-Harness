---
doc_id: rb-queue-worker-oom-crashloop
service: queue-worker
title: Queue worker OOMKilled crashloop on large batch jobs
severity: high
version: 1
status: active
last_reviewed: 2026-01-31
---

## Symptoms
queue-worker pods enter CrashLoopBackOff with Kubernetes exit code 137. Container logs show WORKER_OOM_KILLED and the terminated state reports memory_limit_exceeded. PDF export jobs stall, queue depth climbs, and worker memory usage spikes to the container limit immediately after prefetch_count=100 pulls multiple large payloads simultaneously. Customers receive timeout errors on export downloads.

## Diagnosis
Confirm the failure mode:
kubectl get pods -l app=queue-worker
kubectl describe pod <pod-name> | grep -A5 "Last State"
Look for exit_code=137 memory_limit_exceeded in the terminated container status.
Retrieve previous logs:
kubectl logs <pod-name> --previous | grep "WORKER_OOM_KILLED"
Verify prefetch_count=100 is set in the queue-worker ConfigMap and that memory limits (e.g., 512Mi) are exceeded during PDF export processing. Cross-reference with Prometheus metric container_memory_working_set_bytes approaching the limit.

## Resolution
1. Reduce concurrency immediately: edit the queue-worker ConfigMap to set prefetch_count=10.
kubectl apply -f queue-worker-configmap.yaml
kubectl rollout restart deployment/queue-worker
2. Monitor pod restarts for 10–15 minutes:
kubectl get pods -l app=queue-worker --watch
3. If crashloop persists, temporarily raise the memory limit to 1Gi as a stopgap while engineering implements streaming PDF exports.
4. Verify queue depth returns to normal and no new WORKER_OOM_KILLED events appear.

## Escalation
Page the on-call SRE (severity: high) if queue-worker remains in CrashLoopBackOff after restart or if queue depth exceeds 10,000 messages. Escalate to the platform team if PDF export SLA is breached. Include affected pod names, logs containing exit_code=137 memory_limit_exceeded, and the queue-worker memory dashboard link in the incident ticket.
