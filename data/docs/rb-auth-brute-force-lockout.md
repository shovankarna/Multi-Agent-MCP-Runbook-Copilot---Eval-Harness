---
doc_id: rb-auth-brute-force-lockout
service: auth
title: Auth credential stuffing surge and false user lockouts
severity: high
version: 1
status: active
last_reviewed: 2026-01-30
---

## Symptoms
Auth service (auth) is returning HTTP 423 Locked or 401 Unauthorized for legitimate corporate users despite correct credentials. Logs show a surge marked AUTH_LOCKOUT_SURGE in /var/log/auth/auth.log, with repeated too_many_failed_logins entries originating from a small set of shared corporate NAT IPs. Support tickets report users being locked out without triggering MFA, and auth API latency is elevated as the Redis lockout cache is hammered by aggregated failed attempts behind the NAT gateway.

## Diagnosis
1. Confirm surge volume: `grep -c "AUTH_LOCKOUT_SURGE" /var/log/auth/auth.log` — expect >100 events/min.
2. Identify source IPs: `grep "too_many_failed_logins" /var/log/auth/auth.log | awk '{print $NF}' | sort | uniq -c | sort -rn | head -20`.
3. Compare IPs against corporate NAT range (e.g., 10.128.0.0/16). If matches, lockout is IP-based rather than user-based.
4. Inspect X-Forwarded-For handling: `curl -s http://auth-local:8080/health | jq .trusted_proxies`. If corporate NAT is missing from trusted_proxies, auth treats the NAT IP as the client and aggregates all users behind it.
5. Verify lockout state: `redis-cli GET auth:lockout:<user_id>` returns "locked".

## Resolution
1. Temporarily raise per-IP lockout threshold: edit /etc/auth/config.yaml `lockout.threshold_per_ip: 100` → `500`, then `systemctl reload auth`.
2. Add corporate NAT to trusted_proxies so X-Forwarded-For is parsed correctly: append `10.128.0.0/16` to trusted_proxies and restart auth.
3. Unlock legitimate accounts: `redis-cli --scan --pattern 'auth:lockout:*' | xargs -I {} redis-cli DEL {}` or target specific users with `redis-cli DEL auth:lockout:uid-12345`.
4. Monitor recurrence: `watch -n 10 'grep -c AUTH_LOCKOUT_SURGE /var/log/auth/auth.log'`.
5. Notify affected users and recommend password resets if credential stuffing is suspected.

## Escalation
If lockout persists after config changes or Redis deletion fails, page on-call SRE (auth-team@) and escalate to Security Operations for possible credential stuffing. If auth becomes unresponsive, restart pods: `kubectl rollout restart deployment/auth -n prod`. Severity: High. Incident commander opens a PagerDuty incident and notifies Identity & Access Management.
