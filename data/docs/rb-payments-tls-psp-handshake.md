---
doc_id: rb-payments-tls-psp-handshake
service: payments
title: Payment processor mTLS certificate expiry and handshake failure
severity: critical
version: 1
status: active
last_reviewed: 2026-02-10
---

## Symptoms
Payments service reports critical outbound failures to the acquiring bank gateway. Checkout and refund APIs return 502/504 errors. Application logs contain `PSP_MTLS_HANDSHAKE_FAILED` and `x509: certificate has expired`. Client-side TLS errors surface as `SSL_ERROR_EXPIRED_CERT`. Dashboards show payments outbound TLS handshake latency spiking and success rate below 95%. The mTLS client certificate used for mutual authentication was not rotated in Vault before expiry.

## Diagnosis
1. Confirm the expired certificate in Vault:
   `vault read secret/payments/acquiring-bank/mtls-client-cert`
   Compare the `expiration` field against the current date.
2. Inspect recent payments pod logs:
   `kubectl logs -l app=payments -c payments --tail=100 | grep -E "PSP_MTLS_HANDSHAKE_FAILED|x509: certificate has expired"`
3. Verify the TLS endpoint directly:
   `openssl s_client -connect acquiring-bank.example.com:443 -cert /etc/payments/tls/client.crt -key /etc/payments/tls/client.key`
   Expect certificate verification failure or expired cert error.
4. Confirm the active certificate serial does not match the latest Vault version.

## Resolution
1. Upload a new client certificate and private key to Vault:
   `vault write secret/payments/acquiring-bank/mtls-client-cert certificate=@new.crt private_key=@new.key`
2. Update the payments Kubernetes secret referencing the Vault path, or trigger Vault agent sidecar re-authentication.
3. Restart payments pods to load the new certificate:
   `kubectl rollout restart deployment/payments`
4. Wait for new pods to become ready, then verify:
   `kubectl logs -l app=payments -c payments --tail=50 | grep PSP_MTLS_HANDSHAKE_FAILED`
   Confirm zero new errors and outbound success rate returns to >99%.
5. Create a certificate rotation reminder 30 days before next expiry.

## Escalation
If handshake failures persist after restart, escalate to the payments on-call engineer and acquiring bank NOC. Provide `PSP_MTLS_HANDSHAKE_FAILED` log samples and the certificate serial. Severity: critical. Engage platform security if Vault write access is unavailable. Target resolution window: under 60 minutes.
