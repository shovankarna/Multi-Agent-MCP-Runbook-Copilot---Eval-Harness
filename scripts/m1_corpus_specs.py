# scripts/m1_corpus_specs.py: Defines the structured scenario specifications for all
# 40 baseline runbooks (`data/docs`) and 4 revised v2 runbooks (`data/docs_updates`).
# Fits in the system as the single source of truth read by `scripts/m1_generate_corpus.py`
# so corpus size can be expanded anytime without touching generator logic.

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Severity = Literal["low", "medium", "high", "critical"]


@dataclass(frozen=True)
class RunbookSpec:
    """Metadata and scenario guidance used to synthesize one Markdown runbook."""

    doc_id: str
    service: str
    title: str
    severity: Severity
    version: int
    status: Literal["active", "deprecated"]
    last_reviewed: str
    scenario_notes: str
    log_markers: tuple[str, ...]


# 8 fictional services x 5 runbooks = 40 baseline runbooks.
# Deliberate near-duplicates and overlapping terms (e.g., timeouts, connection pools,
# stale caches, TLS/cert errors) make retrieval non-trivial for M3/M6.
BASELINE_SPECS: list[RunbookSpec] = [
    # --- 1. payments (5) ---
    RunbookSpec(
        doc_id="rb-payments-timeouts",
        service="payments",
        title="Payment gateway upstream timeouts",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2026-01-15",
        scenario_notes=(
            "Synchronous card-authorization calls to external PSP time out at 10s, "
            "causing HTTP 504 on /v1/charges. Distinguish from async webhook timeouts."
        ),
        log_markers=("PSP_UPSTREAM_TIMEOUT", "upstream_timeout_ms=10000", "POST /v1/charges 504"),
    ),
    RunbookSpec(
        doc_id="rb-payments-webhook-timeouts",
        service="payments",
        title="Payment webhook delivery timeouts and backoff",
        severity="medium",
        version=1,
        status="active",
        last_reviewed="2026-01-18",
        scenario_notes=(
            "Outbound merchant webhook callbacks time out after 5s; NOT card charge "
            "timeouts. Inspect webhook_dispatcher worker lag and circuit breaker state."
        ),
        log_markers=("WEBHOOK_DELIVERY_TIMEOUT", "merchant_callback_504"),
    ),
    RunbookSpec(
        doc_id="rb-payments-idempotency-retry-storm",
        service="payments",
        title="Payments idempotency key conflict and retry storm",
        severity="critical",
        version=1,
        status="active",
        last_reviewed="2026-02-01",
        scenario_notes=(
            "Mobile clients retry without reusing Idempotency-Key or collide on lock in "
            "Redis, triggering HTTP 409/429 bursts and duplicate charge risk."
        ),
        log_markers=("IDEMPOTENCY_LOCK_CONTENTION", "HTTP 409 duplicate_idempotency_key"),
    ),
    RunbookSpec(
        doc_id="rb-payments-ledger-mismatch",
        service="payments",
        title="Payments double-entry ledger reconciliation mismatch",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2026-01-22",
        scenario_notes=(
            "Nightly settlement job reports imbalanced sum(debits) != sum(credits) "
            "due to partial refund state transition or stuck pending captures."
        ),
        log_markers=("LEDGER_RECON_MISMATCH", "settlement_delta_cents"),
    ),
    RunbookSpec(
        doc_id="rb-payments-tls-psp-handshake",
        service="payments",
        title="Payment processor mTLS certificate expiry and handshake failure",
        severity="critical",
        version=1,
        status="active",
        last_reviewed="2026-02-10",
        scenario_notes=(
            "Outbound TLS handshake to acquiring bank fails with SSL_ERROR_EXPIRED_CERT "
            "after client certificate rotation was missed in Vault."
        ),
        log_markers=("PSP_MTLS_HANDSHAKE_FAILED", "x509: certificate has expired"),
    ),
    # --- 2. api-gateway (5) ---
    RunbookSpec(
        doc_id="rb-api-gateway-upstream-timeouts",
        service="api-gateway",
        title="API gateway 504 upstream request timeouts",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2026-01-19",
        scenario_notes=(
            "Envoy/gateway proxy hits route-level 15s idle/response timeout across "
            "multiple backend services. Check upstream_reset_before_response_started."
        ),
        log_markers=("GW_UPSTREAM_TIMEOUT_504", "upstream_rq_timeout"),
    ),
    RunbookSpec(
        doc_id="rb-api-gateway-rate-limiter-redis",
        service="api-gateway",
        title="API gateway distributed rate limiter fail-open errors",
        severity="medium",
        version=1,
        status="active",
        last_reviewed="2026-01-25",
        scenario_notes=(
            "Gateway token-bucket Lua script fails when Redis latency spikes, causing "
            "either unintended 429 rejections or fail-open bypass alerts."
        ),
        log_markers=("RATELIMIT_REDIS_ERR", "rate_limit_script_timeout"),
    ),
    RunbookSpec(
        doc_id="rb-api-gateway-502-bad-gateway",
        service="api-gateway",
        title="API gateway 502 bad gateway during pod rollout",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2026-02-02",
        scenario_notes=(
            "Spikes of HTTP 502 with connection reset by peer during backend deploys "
            "because preStop sleep is shorter than endpoint propagation."
        ),
        log_markers=("GW_502_CONN_RESET", "upstream_reset_before_response_started"),
    ),
    RunbookSpec(
        doc_id="rb-api-gateway-cors-preflight",
        service="api-gateway",
        title="API gateway CORS preflight 403 failures after route change",
        severity="low",
        version=1,
        status="active",
        last_reviewed="2026-01-11",
        scenario_notes=(
            "Browser OPTIONS preflight requests return 403 or missing "
            "Access-Control-Allow-Origin headers after new route prefix added."
        ),
        log_markers=("GW_CORS_PREFLIGHT_403", "origin_not_allowed"),
    ),
    RunbookSpec(
        doc_id="rb-api-gateway-tls-cert-reload",
        service="api-gateway",
        title="API gateway ingress TLS certificate reload failure",
        severity="critical",
        version=1,
        status="active",
        last_reviewed="2026-02-08",
        scenario_notes=(
            "Edge gateway serves expired public TLS cert because cert-manager secret "
            "updated on disk without triggering hot SDS reload."
        ),
        log_markers=("GW_TLS_SDS_RELOAD_FAILED", "stale_leaf_cert"),
    ),
    # --- 3. auth (5) ---
    RunbookSpec(
        doc_id="rb-auth-jwt-key-rotation",
        service="auth",
        title="Auth JWT signing key rotation verification failures",
        severity="critical",
        version=1,
        status="active",
        last_reviewed="2026-02-12",
        scenario_notes=(
            "401 Unauthorized spike after JWKS rotation because downstream services "
            "cache JWKS beyond overlap window. Explicitly warn NOT to flush all Redis sessions."
        ),
        log_markers=("JWT_KID_NOT_FOUND", "kid=key-2026-02 verification failed"),
    ),
    RunbookSpec(
        doc_id="rb-auth-legacy-session-cleanup",
        service="auth",
        title="Auth legacy session store manual flush workaround",
        severity="medium",
        version=1,
        status="active",
        last_reviewed="2024-03-10",
        scenario_notes=(
            "Older 2024 runbook describing legacy cookie-session table bloat and recommending "
            "manual session flush during token errors (contradicts newer JWT key-rotation guide)."
        ),
        log_markers=("LEGACY_SESSION_TABLE_FULL", "auth_session_cleanup_lag"),
    ),
    RunbookSpec(
        doc_id="rb-auth-oauth-callback-state",
        service="auth",
        title="OAuth2 SSO callback state mismatch errors",
        severity="medium",
        version=1,
        status="active",
        last_reviewed="2026-01-28",
        scenario_notes=(
            "Enterprise SSO logins fail with invalid_state_param when multi-region "
            "load balancer drops sticky routing or Redis state TTL expires."
        ),
        log_markers=("OAUTH_STATE_MISMATCH", "invalid_state_param"),
    ),
    RunbookSpec(
        doc_id="rb-auth-db-pool-starvation",
        service="auth",
        title="Auth service Postgres connection pool starvation",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2026-02-04",
        scenario_notes=(
            "Auth /oauth/token latency climbs above 3s with pool_acquire_timeout because "
            "refresh-token transactions hold connections during slow audit writes."
        ),
        log_markers=("AUTH_DB_POOL_TIMEOUT", "pool_acquire_timeout_ms=3000"),
    ),
    RunbookSpec(
        doc_id="rb-auth-brute-force-lockout",
        service="auth",
        title="Auth credential stuffing surge and false user lockouts",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2026-01-30",
        scenario_notes=(
            "Shared corporate NAT IPs trigger login lockout threshold; diagnose "
            "X-Forwarded-For parsing and unlock legitimate accounts safely."
        ),
        log_markers=("AUTH_LOCKOUT_SURGE", "too_many_failed_logins"),
    ),
    # --- 4. postgres (5) ---
    RunbookSpec(
        doc_id="rb-postgres-connection-pool-exhaustion",
        service="postgres",
        title="Postgres max_connections and PgBouncer pool exhaustion",
        severity="critical",
        version=1,
        status="active",
        last_reviewed="2026-02-05",
        scenario_notes=(
            "Clients receive 'remaining connection slots are reserved for non-replication "
            "superuser connections' or PgBouncer cl_waiting backlog."
        ),
        log_markers=("PG_MAX_CONNECTIONS", "remaining connection slots are reserved"),
    ),
    RunbookSpec(
        doc_id="rb-postgres-replication-lag",
        service="postgres",
        title="Postgres read replica WAL replication lag",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2026-01-16",
        scenario_notes=(
            "Read replicas fall >30s behind primary due to long-running analytical query "
            "causing hot_standby_feedback conflicts or WAL disk IO saturation."
        ),
        log_markers=("PG_REPLICATION_LAG_HIGH", "wal_replay_lag_seconds"),
    ),
    RunbookSpec(
        doc_id="rb-postgres-deadlock-burst",
        service="postgres",
        title="Postgres transaction deadlock burst on orders table",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2026-01-29",
        scenario_notes=(
            "SQLSTATE 40P01 deadlock detected between batch settlement updater and "
            "checkout API acquiring row locks in opposite order."
        ),
        log_markers=("PG_DEADLOCK_40P01", "deadlock detected"),
    ),
    RunbookSpec(
        doc_id="rb-postgres-autovacuum-bloat",
        service="postgres",
        title="Postgres table bloat and transaction ID wraparound warning",
        severity="critical",
        version=1,
        status="active",
        last_reviewed="2026-02-09",
        scenario_notes=(
            "Autovacuum falls behind on high-churn events table; pg_stat_activity shows "
            "idle-in-transaction blockers preventing dead tuple cleanup."
        ),
        log_markers=("PG_XID_WRAPAROUND_WARN", "autovacuum_lag_tuples"),
    ),
    RunbookSpec(
        doc_id="rb-postgres-disk-wal-full",
        service="postgres",
        title="Postgres WAL volume disk pressure and checkpoint stall",
        severity="critical",
        version=1,
        status="active",
        last_reviewed="2026-02-11",
        scenario_notes=(
            "pg_wal fills >90% disk because an orphaned replication slot prevents WAL "
            "segment recycling; do NOT delete pg_wal files manually."
        ),
        log_markers=("PG_WAL_DISK_FULL", "inactive_replication_slot_retaining_wal"),
    ),
    # --- 5. redis (5) ---
    RunbookSpec(
        doc_id="rb-redis-eviction-oom",
        service="redis",
        title="Redis OOM maxmemory limit and key eviction spike",
        severity="critical",
        version=1,
        status="active",
        last_reviewed="2026-01-20",
        scenario_notes=(
            "Redis returns OOM command not allowed when used memory > 'maxmemory' or "
            "evicted_keys surges after un-TTLed session keys accumulate."
        ),
        log_markers=("REDIS_OOM_MAXMEMORY", "OOM command not allowed when used memory"),
    ),
    RunbookSpec(
        doc_id="rb-redis-connection-pool-exhaustion",
        service="redis",
        title="Redis client connection pool exhaustion and maxclients limit",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2026-02-03",
        scenario_notes=(
            "App pods exhaust local Redis connection pool or hit ERR max number of clients "
            "reached due to leaked blocking BLPOP connections."
        ),
        log_markers=("REDIS_MAX_CLIENTS", "ERR max number of clients reached"),
    ),
    RunbookSpec(
        doc_id="rb-redis-cache-stampede",
        service="redis",
        title="Redis hot-key cache stampede after TTL expiry",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2026-01-27",
        scenario_notes=(
            "Simultaneous expiry of popular catalog/feature-flag keys drives a thundering "
            "herd to Postgres; mitigate with jittered TTL and singleflight locking."
        ),
        log_markers=("REDIS_CACHE_STAMPEDE", "hot_key_miss_storm"),
    ),
    RunbookSpec(
        doc_id="rb-redis-cluster-failover",
        service="redis",
        title="Redis Sentinel primary failover and read-only replica errors",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2026-02-06",
        scenario_notes=(
            "Clients see READONLY You can't write against a read only replica after "
            "Sentinel promotion when client pool caches stale primary DNS/IP."
        ),
        log_markers=("REDIS_READONLY_ERR", "READONLY You can't write against a read only replica"),
    ),
    RunbookSpec(
        doc_id="rb-redis-slowlog-keys-blocking",
        service="redis",
        title="Redis event-loop stall from KEYS and large HGETALL commands",
        severity="medium",
        version=1,
        status="active",
        last_reviewed="2026-01-14",
        scenario_notes=(
            "Single-threaded Redis main loop stalls >200ms because a debug job ran KEYS * "
            "or a giant hash key; diagnose via SLOWLOG GET."
        ),
        log_markers=("REDIS_SLOWLOG_STALL", "slowlog_duration_us"),
    ),
    # --- 6. queue-worker (5) ---
    RunbookSpec(
        doc_id="rb-queue-worker-dlq-spike",
        service="queue-worker",
        title="Queue worker dead-letter queue (DLQ) depth spike",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2026-02-07",
        scenario_notes=(
            "Poison-pill JSON payload or downstream schema change causes max_retries=5 "
            "exhaustion and DLQ depth >5000. Quarantine poison messages before replay."
        ),
        log_markers=("WORKER_DLQ_SPIKE", "DLQ depth exceeded 5000"),
    ),
    RunbookSpec(
        doc_id="rb-queue-worker-consumer-lag",
        service="queue-worker",
        title="Queue worker consumer group lag and slow partition",
        severity="medium",
        version=1,
        status="active",
        last_reviewed="2026-01-24",
        scenario_notes=(
            "One partition accumulates 100k+ unacked messages while other consumers sit "
            "idle due to skewed partition key (hot tenant_id)."
        ),
        log_markers=("WORKER_CONSUMER_LAG", "partition_skew_lag"),
    ),
    RunbookSpec(
        doc_id="rb-queue-worker-oom-crashloop",
        service="queue-worker",
        title="Queue worker OOMKilled crashloop on large batch jobs",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2026-01-31",
        scenario_notes=(
            "Worker pods hit Kubernetes exit code 137 (OOMKilled) when prefetch_count=100 "
            "loads huge PDF export payloads simultaneously."
        ),
        log_markers=("WORKER_OOM_KILLED", "exit_code=137 memory_limit_exceeded"),
    ),
    RunbookSpec(
        doc_id="rb-queue-worker-visibility-timeout",
        service="queue-worker",
        title="Queue worker visibility timeout expiry causing duplicate jobs",
        severity="medium",
        version=1,
        status="active",
        last_reviewed="2026-01-17",
        scenario_notes=(
            "Jobs taking >60s exceed queue visibility timeout and get redelivered to a "
            "second worker while still running; enable heartbeat lease extension."
        ),
        log_markers=("WORKER_VISIBILITY_EXPIRED", "duplicate_lease_redelivery"),
    ),
    RunbookSpec(
        doc_id="rb-queue-worker-graceful-shutdown",
        service="queue-worker",
        title="Queue worker SIGTERM mid-job termination during deploy",
        severity="low",
        version=1,
        status="active",
        last_reviewed="2026-01-12",
        scenario_notes=(
            "Rolling updates SIGKILL workers after 30s before in-flight tasks finish, "
            "leaving jobs stuck in processing state."
        ),
        log_markers=("WORKER_SIGTERM_ABORT", "graceful_drain_timeout"),
    ),
    # --- 7. search (5) ---
    RunbookSpec(
        doc_id="rb-search-index-lag-stale-results",
        service="search",
        title="Search indexing pipeline lag and stale query results",
        severity="medium",
        version=1,
        status="active",
        last_reviewed="2026-02-01",
        scenario_notes=(
            "Catalog updates take >15 minutes to appear in search results due to bulk "
            "indexer queue backlog or refresh_interval misconfiguration."
        ),
        log_markers=("SEARCH_INDEX_LAG", "bulk_index_queue_delay_s"),
    ),
    RunbookSpec(
        doc_id="rb-search-query-timeout-regex",
        service="search",
        title="Search node CPU spike and query timeouts from wildcard queries",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2026-02-05",
        scenario_notes=(
            "Leading-wildcard (*foo*) or deep pagination (from+size > 10000) exhausts "
            "search threadpool queue and triggers 503/504 query timeouts."
        ),
        log_markers=("SEARCH_QUERY_TIMEOUT", "rejected_execution_exception"),
    ),
    RunbookSpec(
        doc_id="rb-search-shard-unassigned",
        service="search",
        title="Search cluster yellow/red status from unassigned shards",
        severity="critical",
        version=1,
        status="active",
        last_reviewed="2026-02-09",
        scenario_notes=(
            "Cluster turns red after a data node restarts and disk watermark (>85%) blocks "
            "shard allocation."
        ),
        log_markers=("SEARCH_SHARD_UNASSIGNED", "disk_watermark_exceeded"),
    ),
    RunbookSpec(
        doc_id="rb-search-mapping-explosion",
        service="search",
        title="Search index mapping field limit exceeded errors",
        severity="medium",
        version=1,
        status="active",
        last_reviewed="2026-01-23",
        scenario_notes=(
            "Dynamic JSON metadata keys push index.mapping.total_fields.limit past 1000, "
            "causing document indexing rejections."
        ),
        log_markers=("SEARCH_MAPPING_LIMIT", "Limit of total fields [1000] exceeded"),
    ),
    RunbookSpec(
        doc_id="rb-search-jvm-gc-pause",
        service="search",
        title="Search data node long JVM GC pauses and node dropouts",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2024-05-02",
        scenario_notes=(
            "Older 2024 runbook covering JVM heap pressure and fielddata cache blowup; "
            "includes older recommendation to bump heap past 32GB (note compressed oops tradeoff)."
        ),
        log_markers=("SEARCH_GC_PAUSE_LONG", "gc_overhead_pause_ms"),
    ),
    # --- 8. cdn (5) ---
    RunbookSpec(
        doc_id="rb-cdn-origin-502",
        service="cdn",
        title="CDN edge 502 origin unreachable and TLS SNI mismatch",
        severity="critical",
        version=1,
        status="active",
        last_reviewed="2026-02-06",
        scenario_notes=(
            "Edge POPs return 502 Bad Gateway to end users because origin shield fails "
            "TLS SNI verification or origin health check flaps."
        ),
        log_markers=("CDN_ORIGIN_502", "origin_tls_sni_mismatch"),
    ),
    RunbookSpec(
        doc_id="rb-cdn-stale-cache-purge",
        service="cdn",
        title="CDN stale asset served after deploy and purge lag",
        severity="medium",
        version=1,
        status="active",
        last_reviewed="2026-01-26",
        scenario_notes=(
            "Users receive old JS bundle or HTML pointing to missing hashed chunks because "
            "surrogate-key purge job failed or Cache-Control s-maxage was too long."
        ),
        log_markers=("CDN_STALE_ASSET", "surrogate_purge_failed"),
    ),
    RunbookSpec(
        doc_id="rb-cdn-cache-hit-ratio-drop",
        service="cdn",
        title="CDN cache hit ratio drop and origin bandwidth surge",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2026-02-03",
        scenario_notes=(
            "Cache hit ratio drops from 92% to 35% after marketing campaign adds unique "
            "utm_* query parameters included in cache key."
        ),
        log_markers=("CDN_HIT_RATIO_DROP", "cache_key_utm_bust"),
    ),
    RunbookSpec(
        doc_id="rb-cdn-waf-false-positive",
        service="cdn",
        title="CDN WAF rule false-positive 403 blocking legitimate API traffic",
        severity="high",
        version=1,
        status="active",
        last_reviewed="2026-01-29",
        scenario_notes=(
            "New OWASP SQLi/XSS WAF rule blocks valid JSON payloads on /v1/search; "
            "verify rule ID in edge logs before switching rule to log-only."
        ),
        log_markers=("CDN_WAF_BLOCK_403", "waf_rule_id=942100"),
    ),
    RunbookSpec(
        doc_id="rb-cdn-signed-url-clock-skew",
        service="cdn",
        title="CDN signed media URL 403 failures from origin clock skew",
        severity="low",
        version=1,
        status="active",
        last_reviewed="2026-01-13",
        scenario_notes=(
            "Private media downloads fail immediately with 403 SignatureExpired because "
            "signing service NTP drifted >60s ahead of edge POP clocks."
        ),
        log_markers=("CDN_SIGNED_URL_403", "ntp_clock_skew_seconds"),
    ),
]


# 4 revised v2 runbooks written to `data/docs_updates/` for M2b incremental versioning tests.
# Each shares the exact `doc_id` of an active v1 runbook in `data/docs/` but introduces
# updated diagnostics/thresholds so we can verify M2b marks v1 superseded and serves v2.
UPDATE_SPECS: list[RunbookSpec] = [
    RunbookSpec(
        doc_id="rb-payments-timeouts",
        service="payments",
        title="Payment gateway upstream timeouts",
        severity="high",
        version=2,
        status="active",
        last_reviewed="2026-03-01",
        scenario_notes=(
            "v2 UPDATE: Timeout threshold lowered from 10s to 6s with automatic failover "
            "to secondary acquirer PSP-B via feature flag `payments.psp_failover_enabled`."
        ),
        log_markers=("PSP_UPSTREAM_TIMEOUT", "upstream_timeout_ms=6000", "payments.psp_failover_enabled"),
    ),
    RunbookSpec(
        doc_id="rb-redis-eviction-oom",
        service="redis",
        title="Redis OOM maxmemory limit and key eviction spike",
        severity="critical",
        version=2,
        status="active",
        last_reviewed="2026-03-02",
        scenario_notes=(
            "v2 UPDATE: Memory policy standardized on `volatile-lfu` instead of `noeviction` "
            "for cache clusters, and added `redis-cli --bigkeys` / `MEMORY USAGE` triage step."
        ),
        log_markers=("REDIS_OOM_MAXMEMORY", "volatile-lfu"),
    ),
    RunbookSpec(
        doc_id="rb-postgres-replication-lag",
        service="postgres",
        title="Postgres read replica WAL replication lag",
        severity="high",
        version=2,
        status="active",
        last_reviewed="2026-03-03",
        scenario_notes=(
            "v2 UPDATE: Added automated read-pool drain when `wal_replay_lag_seconds > 15` "
            "(down from 30s) and explicit `pg_terminate_backend` guardrails."
        ),
        log_markers=("PG_REPLICATION_LAG_HIGH", "wal_replay_lag_seconds"),
    ),
    RunbookSpec(
        doc_id="rb-cdn-origin-502",
        service="cdn",
        title="CDN edge 502 origin unreachable and TLS SNI mismatch",
        severity="critical",
        version=2,
        status="active",
        last_reviewed="2026-03-04",
        scenario_notes=(
            "v2 UPDATE: Added multi-POP origin-shield bypass procedure and automated "
            "synthetic probe verification before re-enabling primary origin pool."
        ),
        log_markers=("CDN_ORIGIN_502", "origin_tls_sni_mismatch"),
    ),
]
