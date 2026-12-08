---
doc_id: rb-search-query-timeout-regex
service: search
title: Search node CPU spike and query timeouts from wildcard queries
severity: high
version: 1
status: active
last_reviewed: 2026-02-05
---

## Symptoms
Search service returns 503 Service Unavailable or 504 Gateway Timeout on query endpoints. Affected search nodes show CPU sustained above 90% and the search thread pool queue is full. Clients experience query latency spikes exceeding 30s, and dashboards alert on `search_request_errors_total` rising above baseline. The failure mode is threadpool exhaustion caused by expensive leading-wildcard queries (e.g., `*foo*`) or deep pagination requests where `from + size > 10000`.

## Diagnosis
Confirm the incident by searching logs for the exact error markers:

`grep "SEARCH_QUERY_TIMEOUT" /var/log/search/search.log`
`grep "rejected_execution_exception" /var/log/search/search.log`

Inspect thread pool state on each search node:

`curl -s http://<search-node>:9200/_cat/thread_pool/search?v`

Look for `queue` near capacity and `rejected` counters increasing. Identify offending tasks:

`curl -s http://<search-node>:9200/_tasks?actions=*search&detailed`

Filter for requests containing leading wildcards or `from` values greater than 10000. Correlate timestamps with the CPU spike to confirm the failing node(s).

## Resolution
Cancel long-running search tasks:

`curl -XPOST http://<search-node>:9200/_tasks/<task_id>/_cancel`

Apply an immediate query guard at the ingress gateway: reject leading-wildcard patterns (`*foo*`) and cap `from + size` at 10000. If traffic is legitimate, scale out the search cluster by adding one or two data nodes and rebalance shards. Temporarily raise the search thread pool queue size only as a stopgap, then revert after the incident. Restart the search service on affected nodes if the thread pool remains blocked after task cancellation.

## Escalation
If 503/504 errors persist for more than 15 minutes after mitigation, page the on-call SRE via PagerDuty. Engage the search platform team if wildcard query abuse continues or if shard rebalancing does not relieve CPU pressure. File a post-incident review within 24 hours and add query pattern rate limiting to the backlog.
