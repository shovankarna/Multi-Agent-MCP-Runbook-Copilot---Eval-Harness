---
doc_id: rb-api-gateway-tls-cert-reload
service: api-gateway
title: API gateway ingress TLS certificate reload failure
severity: critical
version: 1
status: active
last_reviewed: 2026-02-08
---

## Symptoms
Users report `ERR_CERT_DATE_INVALID` or `SEC_ERROR_EXPIRED_CERTIFICATE` when accessing the API Gateway. Monitoring alerts trigger for `api_gateway_tls_expiry_days < 3`. Despite `cert-manager` showing a successful renewal of the Kubernetes secret, the edge gateway continues to serve the expired certificate to clients.

## Diagnosis
Verify if the gateway is failing to pick up the updated secret from the Secret Discovery Service (SDS).

1. Check the gateway logs for the specific reload failure marker:
   `kubectl logs -l app=api-gateway -c gateway | grep "GW_TLS_SDS_RELOAD_FAILED"`
2. Inspect the current certificate being served by the gateway:
   `echo | openssl s_client -connect api.example.com:443 2>/dev/null | openssl x509 -noout -dates`
3. Compare the served date with the secret in Kubernetes:
   `kubectl get secret tls-api-gateway-cert -o jsonpath='{.data.tls\.crt}' | base64 -d | openssl x509 -noout -dates`
4. Confirm the presence of the `stale_leaf_cert` warning in the gateway's debug logs, indicating the SDS watcher is disconnected or stalled.

## Resolution
If the secret is updated but the gateway is stalled, force a reload of the TLS configuration.

1. **Trigger a Graceful Reload**: Send a SIGHUP to the gateway process to force a configuration refresh:
   `kubectl exec -it <gateway-pod-name> -c gateway -- kill -1 1`
2. **Hard Restart**: If SIGHUP fails to resolve the `stale_leaf_cert` state, perform a rolling restart of the deployment to clear the SDS cache:
   `kubectl rollout restart deployment api-gateway`
3. **Verify Fix**: Re-run the `openssl s_client` command to ensure the new expiration date is active.

## Escalation
If the rolling restart does not resolve the issue or `GW_TLS_SDS_RELOAD_FAILED` persists:
- Escalate to the **Platform Infrastructure Team** to investigate `cert-manager` webhook latency.
- Contact the **Security Team** if the secret itself is found to be incorrectly issued or missing from the namespace.
