---
doc_id: rb-redis-connection-pool-exhaustion
service: redis
title: Redis client connection pool exhaustion and maxclients limit
severity: high
version: 1
status: active
last_reviewed: 2026-02-03
---

## Symptoms
*   Application pods report `TimeoutException` or `ConnectionPoolTimeoutException` when attempting to acquire a Redis connection.
*   Increased latency in services relying on Redis for caching or queueing.
*   Application logs contain the specific error marker: `ERR max number of clients reached`.
*   Monitoring alerts trigger for `redis_connected_clients` approaching the configured `maxclients` limit.

## Diagnosis
1.  **Check Redis Server Capacity:**
    Connect via `redis-cli` and check the current client count against the limit:
    ```bash
    redis-cli info clients
    # Look for connected_clients and maxclients
    ```
2.  **Identify Leaked Connections:**
    Check for a high number of idle connections or blocking operations (e.g., `BLPOP`) that are not being closed:
    ```bash
    redis-cli client list | grep "cmd=blpop" | wc -l
    ```
3.  **Verify Log Markers:**
    Search centralized logs (Splunk/ELK) for the `REDIS_MAX_CLIENTS` marker or the string `ERR max number of clients reached` to confirm if the bottleneck is at the server level or the client-side pool.
4.  **Analyze Client Distribution:**
    Determine if a single pod is monopolizing connections:
    ```bash
    redis-cli client list | awk '{print $3}' | cut -d: -f1 | sort | uniq -c | sort -nr
    ```

## Resolution
1.  **Immediate Mitigation (Clear Idle Clients):**
    If the server is unresponsive, kill idle connections to free up slots:
    ```bash
    redis-cli client kill type normal
    ```
2.  **Temporary Capacity Increase:**
    If hardware permits, increase the `maxclients` limit dynamically:
    ```bash
    redis-cli config set maxclients 10000
    ```
3.  **Application Restart:**
    Perform a rolling restart of the application pods to clear leaked local connection pools and reset `BLPOP` listeners.
4.  **Long-term Fix:**
    Review code for missing `connection.close()` calls or improper timeout settings on blocking pops.

## Escalation
*   **Redis Infrastructure Team:** If `maxclients` is increased but memory usage spikes or the server becomes unstable.
*   **Backend Engineering Lead:** If the leak persists after a rolling restart, indicating a systemic bug in the connection pooling logic.
*   **SRE On-call:** If the issue impacts multiple clusters or causes a cascading failure across the service mesh.
