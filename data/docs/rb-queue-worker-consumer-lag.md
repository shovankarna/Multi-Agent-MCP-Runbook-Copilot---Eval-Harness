---
doc_id: rb-queue-worker-consumer-lag
service: queue-worker
title: Queue worker consumer group lag and slow partition
severity: medium
version: 1
status: active
last_reviewed: 2026-01-24
---

## Symptoms
*   **Alerting:** `QueueWorkerLagHigh` firing for the `queue-worker` service.
*   **Metrics:** Prometheus shows a spike in `kafka_consumergroup_lag` exceeding 100k messages for a single partition, while other partitions remain near zero.
*   **Logs:** Frequent occurrences of `WORKER_CONSUMER_LAG` in the application logs.
*   **Behavior:** Increased end-to-end processing latency for a specific subset of users/tenants, while the rest of the system performs normally.

## Diagnosis
1.  **Identify the Hot Partition:**
    Run the following to identify which partition is lagging:
    `kafka-consumer-groups --bootstrap-server kafka:9092 --describe --group queue-worker-group`
2.  **Verify Skew:**
    Check logs for the `partition_skew_lag` marker to confirm if a specific `tenant_id` is saturating the partition:
    `kubectl logs -l app=queue-worker | grep "partition_skew_lag"`
3.  **Analyze Throughput:**
    Check the processing rate per pod. If one pod is at 100% CPU while others are idle, the issue is confirmed as a hot partition key (skewed `tenant_id`).

## Resolution
1.  **Immediate Mitigation (Scale Out):**
    Increase the number of worker replicas to the maximum allowed by the partition count to ensure no partition is shared:
    `kubectl scale deployment queue-worker --replicas=<partition_count>`
2.  **Temporary Throughput Boost:**
    If the worker is CPU-bound, increase the resource limits for the `queue-worker` deployment to allow the lagging pod to process the backlog faster.
3.  **Long-term Fix:**
    If the skew persists, coordinate with the upstream producer team to implement a more granular partitioning key (e.g., `tenant_id` + `random_suffix`) to distribute the load across multiple partitions.

## Escalation
*   **Primary:** On-call SRE for `queue-worker`.
*   **Secondary:** Kafka Infrastructure Team if partition rebalancing is required.
*   **Engineering:** Backend Team (Producer side) if the `tenant_id` skew requires a code change to the partitioning logic.
