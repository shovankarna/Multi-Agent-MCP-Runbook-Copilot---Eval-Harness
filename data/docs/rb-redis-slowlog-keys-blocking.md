---
doc_id: rb-redis-slowlog-keys-blocking
service: redis
title: Redis event-loop stall from KEYS and large HGETALL commands
severity: medium
version: 1
status: active
last_reviewed: 2026-01-14
---

## Symptoms
Redis event-loop stall causes elevated latency across the service. Clients experience p99 response times above 200ms, connection pool exhaustion, and `redis.exceptions.TimeoutError` in application logs. The metric `redis_blocked_clients` rises while `redis_instantaneous_ops_per_sec` drops. Logs contain the marker `REDIS_SLOWLOG_STALL` with `slowlog_duration_us` exceeding 200000 microseconds.

## Diagnosis
Confirm the stall is caused by a blocking command in the single-threaded Redis main loop:

`redis-cli SLOWLOG GET 10`

Look for slowlog entries where `command` is `KEYS *` or `HGETALL <large_hash_key>` and `duration` is greater than 200000 microseconds. Verify with:

`redis-cli INFO stats | grep slowlog`
`redis-cli INFO clients | grep blocked_clients`

Identify the offending client:

`redis-cli CLIENT LIST`

Match the client address and command to the slowlog entry, then correlate with a recent debug job or deploy that introduced full keyscan or oversized hash access.

## Resolution
Terminate the blocking client if it is safe to do so:

`redis-cli CLIENT KILL <ip:port>`

If the command cannot be killed and no replica is ready for failover, wait for completion; do not force `SHUTDOWN` unless failover is verified. Reset the slowlog to establish a clean baseline:

`redis-cli SLOWLOG RESET`

Disable or throttle the debug job. Replace `KEYS *` with `SCAN` and replace large `HGETALL` calls with `HSCAN` or application-side pagination. Tune Redis configuration:

`CONFIG SET slowlog-log-slower-than 100000`
`CONFIG SET slowlog-max-len 128`
`CONFIG REWRITE`

Monitor `slowlog_duration_us` for 15 minutes and confirm p99 latency returns below 50ms.

## Escalation
Page the on-call SRE if the stall persists longer than 5 minutes or affects payment/checkout traffic. Engage the platform team if Redis must be restarted and no healthy replica exists for automatic failover. File a follow-up ticket to remove all `KEYS *` usage from debug scripts and enforce a maximum hash size of 10,000 fields.
