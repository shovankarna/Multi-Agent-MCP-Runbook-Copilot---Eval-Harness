---
doc_id: rb-payments-ledger-mismatch
service: payments
title: Payments double-entry ledger reconciliation mismatch
severity: high
version: 1
status: active
last_reviewed: 2026-01-22
---

## Symptoms
Nightly payments settlement job fails with a high severity alert. Dashboards and worker logs show `LEDGER_RECON_MISMATCH`, and the metric `settlement_delta_cents` is non-zero, confirming `sum(debits) != sum(credits)` for the reconciliation window. Transactions are stuck in `pending_capture` or `partial_refund` states, customer payouts are delayed, and the payments API returns 500 errors on `/v1/settlements/reconcile`.

## Diagnosis
1. Confirm the mismatch marker in logs:
   `grep -r "LEDGER_RECON_MISMATCH" /var/log/payments/settlement-worker/*.log`
2. Check the delta magnitude:
   `psql -d payments_ledger -c "SELECT settlement_delta_cents FROM recon_summary WHERE job_date = CURRENT_DATE - 1 AND abs(settlement_delta_cents) > 0;"`
3. Identify stuck pending captures and partial refunds:
   `psql -d payments_ledger -c "SELECT txn_id, state, amount_cents FROM ledger_entries WHERE state IN ('pending_capture','partial_refund') AND created_at < NOW() - INTERVAL '24 hours';"`
4. Review the audit ledger for missing `REFUND_COMPLETED` events after `REFUND_INITIATED`.

## Resolution
1. Stop the settlement worker so it does not write further imbalanced entries:
   `kubectl scale deployment/payments-settlement-worker -n payments --replicas=0`
2. Resolve stuck `pending_capture` entries by completing the capture or reversing the authorization:
   `psql -d payments_ledger -c "UPDATE ledger_entries SET state = 'captured', settled_at = NOW() WHERE txn_id = '<txn_id>' AND state = 'pending_capture';"`
3. For `partial_refund` entries, insert the missing compensating credit and set state to `refunded` if no refund transaction exists.
4. Re-run reconciliation for the affected date:
   `python3 /opt/payments/scripts/reconcile.py --date <YYYY-MM-DD> --fix-delta`
5. Verify `settlement_delta_cents` returns to 0 and `LEDGER_RECON_MISMATCH` disappears, then scale the worker back up (`--replicas=1`).

## Escalation
Page the payments on-call engineer via PagerDuty (service `payments-platform`). If `settlement_delta_cents` exceeds 100000 cents ($1,000) or the mismatch persists after two reconciliation attempts, declare a SEV-1 incident and escalate to the Payments Engineering lead. Involve the database team if ledger table corruption is suspected. Post the affected `txn_id` list and delta amount in the incident channel.
