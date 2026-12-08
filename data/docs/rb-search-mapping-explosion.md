---
doc_id: rb-search-mapping-explosion
service: search
title: Search index mapping field limit exceeded errors
severity: medium
version: 1
status: active
last_reviewed: 2026-01-23
---

## Symptoms
Search service returns 400 Bad Request or 422 Unprocessable Entity on document indexing requests. Clients report mapping failures when ingesting JSON metadata. Search service logs contain `SEARCH_MAPPING_LIMIT` with the marker `Limit of total fields [1000] exceeded`. Indexing throughput drops for affected indices; existing documents remain searchable, but new dynamic fields are rejected. Index management dashboards show total field counts at or near the 1000 limit.

## Diagnosis
1. Confirm the error marker in search service logs:
   `grep "SEARCH_MAPPING_LIMIT" /var/log/search/search-service.log | tail -n 20`
   Expected output includes `Limit of total fields [1000] exceeded`.
2. Check current field count per index:
   `curl -s localhost:9200/_cat/indices?v | grep search-prod`
   `curl -s "localhost:9200/search-prod-*/_mapping?filter_path=**.mapping" | jq '.[] | .mappings | .fields | length'`
3. Identify dynamic metadata keys driving growth:
   `curl -s "localhost:9200/search-prod-*/_mapping" | jq 'to_entries[] | .value.mappings.properties | keys' | sort | uniq -c | sort -rn | head -n 30`
4. Verify `index.mapping.total_fields.limit` is still at the default 1000:
   `curl -s "localhost:9200/search-prod-*/_settings?pretty" | grep total_fields`

## Resolution
1. Temporarily raise the limit to unblock indexing:
   `curl -X PUT "localhost:9200/search-prod-*/_settings" -H 'Content-Type: application/json' -d '{"index.mapping.total_fields.limit": 2000}'`
2. Reindex affected documents into a new index with explicit, static mappings to stop dynamic field creation.
3. Disable dynamic mapping for metadata in the index template:
   `curl -X PUT "localhost:9200/_index_template/search-metadata-template" -H 'Content-Type: application/json' -d '{"index_patterns":["search-prod-*"],"template":{"mappings":{"dynamic":"strict","properties":{"metadata":{"type":"object","enabled":false}}}}}'`
4. Monitor field count for 24 hours. If growth resumes, revert the limit to 1000 and schedule a mapping cleanup with the data platform team.

## Escalation
- If field count exceeds 2000 or reindexing fails, page the Search Platform on-call engineer.
- If `Limit of total fields [1000] exceeded` persists after raising the limit to 2000, escalate to the SRE Lead and Data Engineering.
- File a Jira ticket in SEARCH-ENG to deprecate unstructured JSON metadata keys and enforce schema validation at the API gateway.
