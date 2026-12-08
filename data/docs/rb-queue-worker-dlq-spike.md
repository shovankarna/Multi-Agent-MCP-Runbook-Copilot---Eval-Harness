---
doc_id: rb-queue-worker-dlq-spike
service: queue-worker
title: Queue worker dead-letter queue (DLQ) depth spike
severity: high
version: 1
status: active
last_reviewed: 2026-02-07
---

## Symptoms
Alert `WORKER_DLQ_SPIKE` is firing for service `queue-worker`. The dead-letter queue depth exceeded 5000 messages, indicating consumers are exhausting `max_retries=5` and offloading failed payloads. Observed symptoms include rising consumer lag, schema validation errors in worker logs, and messages accumulating in the DLQ instead of being processed. Downstream dependent services may experience delayed or missing events.

## Diagnosis
Confirm the alert and metric:
- `kubectl logs -l app=queue-worker --tail=300 | grep "WORKER_DLQ_SPIKE"`
- `kubectl logs -l app=queue-worker --tail=300 | grep "DLQ depth exceeded 5000"`
- Check DLQ depth: `aws sqs get-queue-attributes --queue-url https://sqs.us-east-1.amazonaws.com/.../queue-worker-dlq --attribute-names ApproximateNumberOfMessages`

Inspect DLQ message bodies for malformed JSON or unexpected field types. Compare against the downstream consumer schema version. A poison-pill payload or a downstream schema change typically causes repeated `max_retries=5` exhaustion before messages land in the DLQ.

## Resolution
1. Scale `queue-worker` consumers to 0 to halt DLQ growth while triaging:
   `kubectl scale deployment/queue-worker --replicas=0`
2. Quarantine suspect messages: move messages failing schema validation to an isolation queue for later analysis.
3. Deploy a schema-tolerant handler or revert the downstream schema change, then restore consumers:
   `kubectl scale deployment/queue-worker --replicas=<normal_count>`
4. Replay only clean/quarantined-reviewed DLQ messages after the fix is verified (never blindly replay poison pills):
   `queue-cli dlq replay --queue queue-worker-dlq --batch-size 100`
5. Monitor DLQ depth until it falls below 5000 and stabilizes.

## Escalation
Escalate to the SRE on-call if DLQ depth exceeds 10000 or does not decrease within 30 minutes of remediation. Involve the platform team if a downstream schema change is the root cause. Page the incident commander if event processing delays breach the customer-facing SLO.
