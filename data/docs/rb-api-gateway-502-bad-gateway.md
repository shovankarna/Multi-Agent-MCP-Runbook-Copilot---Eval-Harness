---
doc_id: rb-api-gateway-502-bad-gateway
service: api-gateway
title: API gateway 502 bad gateway during pod rollout
severity: high
version: 1
status: active
last_reviewed: 2026-02-02
---

## Symptoms
api-gateway returns HTTP 502 Bad Gateway with "connection reset by peer" during backend pod rollouts. Failures appear in bursts lasting 30–90 seconds per terminating pod. Access logs contain GW_502_CONN_RESET, and Envoy sidecar logs show upstream_reset_before_response_started. The failure mode is specific to rolling deployments where the gateway forwards traffic to a backend pod that has already stopped accepting connections but has not yet been removed from endpoint slices.

## Diagnosis
Confirm an active rollout:
kubectl rollout status deployment/backend-api -n production

Inspect endpoint propagation:
kubectl get endpoints backend-api -n production -o yaml
kubectl get endpointslice -n production | grep backend-api

Search gateway logs for the exact markers:
kubectl logs -l app=api-gateway -c gateway --tail=200 | grep GW_502_CONN_RESET
kubectl logs -l app=api-gateway -c envoy --tail=200 | grep upstream_reset_before_response_started

Verify preStop hook duration:
kubectl get deployment backend-api -n production -o jsonpath='{.spec.template.spec.containers[0].lifecycle.preStop}'

Root cause: preStop sleep is shorter than endpoint propagation delay, so api-gateway sends requests to a pod after it stops accepting connections but before kube-proxy removes it from the ready endpoint set.

## Resolution
Pause the rollout immediately:
kubectl rollout pause deployment/backend-api -n production

Wait for endpoint slices to converge and no Terminating pods remain:
watch -n 2 kubectl get pods -n production -l app=backend-api

Patch the preStop hook to sleep at least 30 seconds and set terminationGracePeriodSeconds to 60, then redeploy:
kubectl rollout resume deployment/backend-api -n production

If errors persist, roll back:
kubectl rollout undo deployment/backend-api -n production

Monitor 502 rate; it should drop below 0.1% within two minutes.

## Escalation
Page SRE on-call if 502 rate exceeds 5% for five consecutive minutes or if rollback does not restore traffic within ten minutes. Escalate to the platform team if endpoint propagation remains delayed after patching preStop. Contact: #sre-oncall, PagerDuty service api-gateway-prod.
