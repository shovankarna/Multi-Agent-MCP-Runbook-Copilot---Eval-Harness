---
doc_id: rb-search-shard-unassigned
service: search
title: Search cluster yellow/red status from unassigned shards
severity: critical
version: 1
status: active
last_reviewed: 2026-02-09
---

## Symptoms
The search service cluster reports yellow or red health. Clients see `SEARCH_SHARD_UNASSIGNED` errors in API responses, and query latency spikes with partial results or 503s. Logs contain `disk_watermark_exceeded` after a data node restart. Disk usage on affected nodes is above 85%, and `_cat/shards` shows unassigned primary or replica shards.

## Diagnosis
1. Check cluster health:
   `curl -s localhost:9200/_cluster/health?pretty`
   Confirm `status` is red/yellow and `unassigned_shards > 0`.
2. List unassigned shards:
   `curl -s localhost:9200/_cat/shards?v | grep UNASSIGNED`
3. Confirm disk watermark block:
   `grep "disk_watermark_exceeded" /var/log/search/elasticsearch.log`
   `df -h /var/lib/search/data`
   Verify usage exceeds 85% and allocation is blocked by `cluster.routing.allocation.disk.watermark.high`.
4. Root cause: data node restart left shards unassigned; high disk watermark prevents reallocation.

## Resolution
1. Free disk space on the affected data node:
   `find /var/log/search -type f -mtime +7 -delete`
   Remove unnecessary snapshots or old indices if safe.
2. Temporarily raise the allocation watermarks above current disk usage (default low is `85%`, high is `90%`) while freeing space:
   `curl -XPUT localhost:9200/_cluster/settings -H 'Content-Type: application/json' -d '{"transient":{"cluster.routing.allocation.disk.watermark.low":"90%","cluster.routing.allocation.disk.watermark.high":"93%"}}'`
3. Retry failed allocation:
   `curl -XPOST localhost:9200/_cluster/reroute?retry_failed=true`
4. Monitor recovery:
   `watch -n 5 'curl -s localhost:9200/_cluster/health?pretty'`
   Confirm `unassigned_shards` reaches 0 and status returns green.
5. Restore default watermarks once disk usage is below 85%:
   `curl -XPUT localhost:9200/_cluster/settings -H 'Content-Type: application/json' -d '{"transient":{"cluster.routing.allocation.disk.watermark.low":"85%","cluster.routing.allocation.disk.watermark.high":"90%"}}'`

## Escalation
If the cluster remains red after 30 minutes or shards stay unassigned, page the Search Platform on-call. If disk cannot be freed and the node is at risk, request storage expansion from Infrastructure. Attach `SEARCH_SHARD_UNASSIGNED` and `disk_watermark_exceeded` log excerpts to the incident ticket.
