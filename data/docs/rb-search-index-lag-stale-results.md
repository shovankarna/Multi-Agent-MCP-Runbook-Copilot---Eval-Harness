---
doc_id: rb-search-index-lag-stale-results
service: search
title: Search indexing pipeline lag and stale query results
severity: medium
version: 1
status: active
last_reviewed: 2026-02-01
---

## Symptoms
Users report catalog updates (price changes, new SKUs, inventory adjustments) are not reflected in search results for more than 15 minutes after publication. The search service returns stale documents for recently modified products. Monitoring alerts fire for `SEARCH_INDEX_LAG` when the delta between last catalog commit and last indexed document exceeds 900 seconds. The `bulk_index_queue_delay_s` metric climbs above 600s, indicating the indexer cannot keep up with write volume. Query latency may remain normal, but result freshness is degraded.

## Diagnosis
Check the search indexing pipeline dashboard for the `bulk_index_queue_delay_s` metric. If the value exceeds 600s for more than 10 minutes, the bulk indexer queue is backlogged. Confirm with:

`kubectl logs -n search -l app=search-indexer | grep SEARCH_INDEX_LAG`

Look for repeated `SEARCH_INDEX_LAG` entries with lag > 900s. Verify Elasticsearch `refresh_interval` on the catalog index:

`curl -s http://search-es:9200/catalog/_settings | jq '.catalog.settings.index.refresh_interval'`

If `refresh_interval` is set to 30s or higher (default is 1s), newly indexed documents are not visible until the next refresh. Also check indexer consumer lag:

`redis-cli -n 2 XLEN search:index:bulk`

A queue length over 10,000 entries confirms backpressure from the publisher side.

## Resolution
1. Reduce `refresh_interval` temporarily to 1s to expose new documents faster:

`curl -XPUT http://search-es:9200/catalog/_settings -H 'Content-Type: application/json' -d '{"index.refresh_interval":"1s"}'`

2. Drain the bulk indexer queue by scaling indexer replicas:

`kubectl -n search scale deployment search-indexer --replicas=6`

3. If `bulk_index_queue_delay_s` remains above 300s after scaling, pause non-critical catalog reindex jobs:

`kubectl -n search patch cronjob search-full-reindex -p '{"spec":{"suspend":true}}'`

4. Monitor until `bulk_index_queue_delay_s` drops below 120s and `SEARCH_INDEX_LAG` clears. Restore `refresh_interval` to default after backlog clears.

## Escalation
Escalate to the Search Platform team if `bulk_index_queue_delay_s` exceeds 1200s for 30 minutes, or if `SEARCH_INDEX_LAG` persists after indexer scaling and `refresh_interval` adjustment. Page on-call SRE if search results remain stale for over 60 minutes during a promotional event or product launch.
