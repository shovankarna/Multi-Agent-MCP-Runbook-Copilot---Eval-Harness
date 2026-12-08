# scripts/m1_seed_ops_db.py: Creates and seeds `data/ops.db` with realistic
# service logs across all 8 services and an empty `tickets` table (Section 9.2).
# Fits in the system as the M1 operational data seeder; later consumed by `ops-mcp`
# (`query_logs`, `create_ticket`) in M4/M5/M7.
# Run with: uv run python scripts/m1_seed_ops_db.py

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from host.config import load_config

# Seeded log entries aligned with the runbooks in `scripts/m1_corpus_specs.py`
# and the 10 `agent_cases` in `data/eval_dataset.json`.
SEED_LOGS: list[tuple[str, str, str, str, str]] = [
    # --- payments (active incident: PSP upstream timeout + healthy noise) ---
    ("2026-03-01T10:12:01Z", "payments", "INFO", "GET /health 200 ok", "tr-pay-001"),
    ("2026-03-01T10:14:12Z", "payments", "WARN", "PSP latency elevated: p95=4200ms acquirer=psp-alpha", "tr-pay-002"),
    ("2026-03-01T10:15:03Z", "payments", "ERROR", "PSP_UPSTREAM_TIMEOUT: POST /v1/charges 504 upstream_timeout_ms=10000 acquirer=psp-alpha", "tr-pay-003"),
    ("2026-03-01T10:15:18Z", "payments", "ERROR", "PSP_UPSTREAM_TIMEOUT: POST /v1/charges 504 upstream_timeout_ms=10000 acquirer=psp-alpha", "tr-pay-004"),
    ("2026-03-01T10:16:05Z", "payments", "INFO", "WEBHOOK_DISPATCHER: queue_depth=12 avg_delivery_ms=180", "tr-pay-005"),
    # --- api-gateway (502 during rollout) ---
    ("2026-03-01T09:50:10Z", "api-gateway", "INFO", "Route reload completed routes=42", "tr-gw-001"),
    ("2026-03-01T09:52:44Z", "api-gateway", "ERROR", "GW_502_CONN_RESET: upstream_reset_before_response_started backend=checkout-v2 pod_ip=10.4.2.19", "tr-gw-002"),
    ("2026-03-01T09:52:49Z", "api-gateway", "ERROR", "GW_502_CONN_RESET: upstream_reset_before_response_started backend=checkout-v2 pod_ip=10.4.2.21", "tr-gw-003"),
    ("2026-03-01T09:55:00Z", "api-gateway", "INFO", "Endpoint sync settled; 502 error rate returned to 0.0%", "tr-gw-004"),
    # --- auth (JWKS kid verification failure) ---
    ("2026-03-01T10:01:11Z", "auth", "INFO", "JWKS rotation published new active signing key kid=key-2026-02", "tr-auth-001"),
    ("2026-03-01T10:03:20Z", "auth", "ERROR", "JWT_KID_NOT_FOUND: kid=key-2026-02 verification failed on verifier=orders-api (stale JWKS cache)", "tr-auth-002"),
    ("2026-03-01T10:03:45Z", "auth", "ERROR", "JWT_KID_NOT_FOUND: kid=key-2026-02 verification failed on verifier=billing-api (401 spike)", "tr-auth-003"),
    ("2026-03-01T10:04:10Z", "auth", "WARN", "AUTH_DB_POOL_TIMEOUT: pool_acquire_timeout_ms=3000 waiting=4 (recovered)", "tr-auth-004"),
    # --- postgres (max_connections exhaustion) ---
    ("2026-03-01T10:08:00Z", "postgres", "WARN", "PgBouncer pool=app_rw cl_waiting=28 sv_active=98", "tr-pg-001"),
    ("2026-03-01T10:09:14Z", "postgres", "ERROR", "PG_MAX_CONNECTIONS: FATAL: remaining connection slots are reserved for non-replication superuser connections", "tr-pg-002"),
    ("2026-03-01T10:09:30Z", "postgres", "ERROR", "PG_MAX_CONNECTIONS: FATAL: remaining connection slots are reserved for non-replication superuser connections", "tr-pg-003"),
    ("2026-03-01T10:10:02Z", "postgres", "INFO", "PG_REPLICATION_LAG_HIGH: wal_replay_lag_seconds=2.1 (nominal)", "tr-pg-004"),
    # --- redis (OOM maxmemory) ---
    ("2026-03-01T10:11:05Z", "redis", "WARN", "used_memory_bytes=4250000000 maxmemory=4294967296 policy=noeviction", "tr-red-001"),
    ("2026-03-01T10:11:40Z", "redis", "ERROR", "REDIS_OOM_MAXMEMORY: OOM command not allowed when used memory > 'maxmemory' key_prefix=session_tmp:", "tr-red-002"),
    ("2026-03-01T10:11:55Z", "redis", "ERROR", "REDIS_OOM_MAXMEMORY: OOM command not allowed when used memory > 'maxmemory' client=auth-service", "tr-red-003"),
    # --- queue-worker (DLQ depth spike) ---
    ("2026-03-01T10:05:12Z", "queue-worker", "WARN", "Job schema validation failed type=invoice.v2 max_retries=5 reached", "tr-qw-001"),
    ("2026-03-01T10:06:00Z", "queue-worker", "ERROR", "WORKER_DLQ_SPIKE: DLQ depth exceeded 5000 current_depth=6420 queue=billing-events", "tr-qw-002"),
    ("2026-03-01T10:06:30Z", "queue-worker", "ERROR", "WORKER_DLQ_SPIKE: DLQ depth exceeded 5000 current_depth=6890 poison_msg_type=invoice.v2", "tr-qw-003"),
    # --- search (wildcard query timeout) ---
    ("2026-03-01T10:07:10Z", "search", "INFO", "SEARCH_INDEX_LAG: bulk_index_queue_delay_s=4 (healthy)", "tr-srch-001"),
    ("2026-03-01T10:07:50Z", "search", "ERROR", "SEARCH_QUERY_TIMEOUT: rejected_execution_exception on search threadpool pattern='*wireless*charger*' from=12000", "tr-srch-002"),
    ("2026-03-01T10:08:05Z", "search", "WARN", "Node search-data-02 CPU at 96% during leading-wildcard scan", "tr-srch-003"),
    # --- cdn (origin 502 + TLS SNI mismatch) ---
    ("2026-03-01T10:13:01Z", "cdn", "INFO", "POP iad-01 cache hit_ratio=0.91", "tr-cdn-001"),
    ("2026-03-01T10:13:45Z", "cdn", "ERROR", "CDN_ORIGIN_502: origin_tls_sni_mismatch upstream=origin-shield.internal pop=iad-01", "tr-cdn-002"),
    ("2026-03-01T10:14:02Z", "cdn", "ERROR", "CDN_ORIGIN_502: origin_tls_sni_mismatch upstream=origin-shield.internal pop=fra-02", "tr-cdn-003"),
]


def seed_database(db_path: Path) -> tuple[int, int]:
    """Create (or reset) `logs` and `tickets` tables and insert seed logs.

    Inputs:
        db_path: Path to `data/ops.db`.
    Outputs:
        Tuple of (inserted_log_count, ticket_count).
    Why: Recreating tables cleanly keeps M1 seeding idempotent and gives M7 a
    predictable baseline whenever the eval harness resets ticket side effects.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("DROP TABLE IF EXISTS logs")
        cur.execute("DROP TABLE IF EXISTS tickets")

        cur.execute(
            """
            CREATE TABLE logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                service TEXT NOT NULL,
                level TEXT NOT NULL,
                message TEXT NOT NULL,
                trace_id TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                title TEXT NOT NULL,
                severity TEXT NOT NULL CHECK(severity IN ('low', 'medium', 'high', 'critical')),
                root_cause TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open'
            )
            """
        )

        cur.executemany(
            "INSERT INTO logs (timestamp, service, level, message, trace_id) VALUES (?, ?, ?, ?, ?)",
            SEED_LOGS,
        )
        conn.commit()

        log_count = cur.execute("SELECT COUNT(*) FROM logs").fetchone()[0]
        ticket_count = cur.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
        return int(log_count), int(ticket_count)
    finally:
        conn.close()


def main() -> None:
    """Seed `config.paths.ops_db` and print row counts."""
    config = load_config()
    db_path = Path(config.paths.ops_db)
    log_count, ticket_count = seed_database(db_path)
    print(f"Seeded {db_path}: logs={log_count}, tickets={ticket_count}")


if __name__ == "__main__":
    main()
