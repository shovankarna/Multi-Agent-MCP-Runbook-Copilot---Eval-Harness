---
doc_id: rb-search-jvm-gc-pause
service: search
title: Search data node long JVM GC pauses and node dropouts
severity: high
version: 1
status: active
last_reviewed: 2024-05-02
---

## Symptoms
Search data nodes show elevated query latency and intermittent dropouts from the cluster. Logs contain `SEARCH_GC_PAUSE_LONG` with pauses over 5 seconds. JVM metric `gc_overhead_pause_ms` stays above 1000 ms for more than 2 minutes. Fielddata cache evictions rise, and heap usage sits near 90-95% after restarts. Coordinating nodes log connection timeouts to affected data nodes.

## Diagnosis
1. Confirm the GC marker:
   `grep -r "SEARCH_GC_PAUSE_LONG" /var/log/search/*.log | tail -n 20`
2. Check heap usage:
   `curl -s http://<node>:9200/_nodes/stats/jvm | jq '.nodes[].jvm.mem.heap_used_percent'`
   Values above 85% indicate pressure.
3. Inspect fielddata evictions:
   `curl -s http://<node>:9200/_nodes/stats/indices/fielddata | jq '.nodes[].indices.fielddata.evictions'`
   Increasing evictions indicate fielddata blowup on text fields used in aggregations.
4. Review JVM flags:
   `ps -ef | grep search | grep Xmx`
   Older guidance allowed heap above 32GB, but this disables compressed oops and increases native memory pressure.

## Resolution
1. Reduce fielddata pressure: disable fielddata on analyzed text fields not used in aggregations; cap `index.fielddata.cache.size` at 15% of heap.
2. Restart the affected search data node:
   `systemctl restart search-data-node`
3. If heap is under 32GB, set `-Xms30g -Xmx30g` to keep compressed oops enabled. Do not exceed 32GB unless the compressed oops tradeoff is accepted.
4. Enable GC logging:
   `-Xlog:gc*:file=/var/log/search/gc.log:time,uptime:filecount=5,filesize=10M`
5. Rolling restart across data nodes, waiting for green cluster health between nodes.

## Escalation
Page the Search Platform on-call if pauses persist after restart and heap adjustment. Engage the JVM team if `gc_overhead_pause_ms` remains above 2000 ms for 10 minutes post-mitigation. Open a ticket to replace fielddata with doc_values or move heavy aggregations to a dedicated search analytics cluster.
