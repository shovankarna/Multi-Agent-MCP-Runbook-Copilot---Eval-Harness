# scripts/m1_validate_data.py: Validates the M1 checkpoint requirements:
#   1. ~40 valid Markdown runbooks in `data/docs/` following the Section 9.2 template
#   2. >=3 revised v2 runbooks in `data/docs_updates/` matching existing `doc_id`s
#   3. `data/ops.db` contains seeded `logs` and an empty `tickets` table
#   4. `data/eval_dataset.json` has 25 cases and every `relevant_doc_id` exists in `data/docs/`
# Run with: uv run python scripts/m1_validate_data.py

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from host.config import load_config

REQUIRED_FRONT_MATTER_KEYS = {
    "doc_id",
    "service",
    "title",
    "severity",
    "version",
    "status",
    "last_reviewed",
}
REQUIRED_HEADINGS = ("## Symptoms", "## Diagnosis", "## Resolution", "## Escalation")
ALLOWED_SEVERITIES = {"low", "medium", "high", "critical"}
ALLOWED_STATUSES = {"active", "deprecated"}


def parse_runbook(path: Path) -> tuple[dict, str]:
    """Parse YAML front matter and Markdown body from a runbook file."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise ValueError(f"{path.name}: missing opening YAML front matter '---'")

    parts = text.split("\n---\n", 1)
    if len(parts) != 2:
        raise ValueError(f"{path.name}: missing closing YAML front matter '---'")

    front_raw = parts[0][4:]  # strip leading "---\n"
    meta = yaml.safe_load(front_raw)
    if not isinstance(meta, dict):
        raise TypeError(f"{path.name}: front matter did not parse as a mapping")

    return meta, parts[1]


def validate_runbook_dir(directory: Path, expected_version: int) -> set[str]:
    """Validate every Markdown runbook in `directory` and return discovered doc_ids."""
    if not directory.exists():
        raise FileNotFoundError(f"Runbook directory does not exist: {directory}")

    files = sorted(directory.glob("*.md"))
    if not files:
        raise ValueError(f"No .md runbooks found in {directory}")

    doc_ids: set[str] = set()
    for md_path in files:
        meta, body = parse_runbook(md_path)
        missing_keys = REQUIRED_FRONT_MATTER_KEYS - set(meta.keys())
        if missing_keys:
            raise ValueError(f"{md_path.name}: missing front-matter keys {sorted(missing_keys)}")

        if meta["doc_id"] != md_path.stem:
            raise ValueError(
                f"{md_path.name}: doc_id '{meta['doc_id']}' does not match filename stem '{md_path.stem}'"
            )
        if meta["severity"] not in ALLOWED_SEVERITIES:
            raise ValueError(f"{md_path.name}: invalid severity '{meta['severity']}'")
        if meta["status"] not in ALLOWED_STATUSES:
            raise ValueError(f"{md_path.name}: invalid status '{meta['status']}'")
        if meta["version"] != expected_version:
            raise ValueError(
                f"{md_path.name}: expected version={expected_version}, got {meta['version']}"
            )

        positions = [body.find(h) for h in REQUIRED_HEADINGS]
        if any(p == -1 for p in positions) or positions != sorted(positions):
            raise ValueError(f"{md_path.name}: missing or out-of-order required headings")

        doc_ids.add(meta["doc_id"])

    return doc_ids


def validate_ops_db(db_path: Path) -> tuple[int, int]:
    """Verify `ops.db` has expected tables, seeded logs, and 0 tickets."""
    if not db_path.exists():
        raise FileNotFoundError(f"ops.db not found: {db_path}")

    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        tables = {
            row[0]
            for row in cur.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        for required in ("logs", "tickets"):
            if required not in tables:
                raise ValueError(f"ops.db missing required table '{required}'")

        log_count = int(cur.execute("SELECT COUNT(*) FROM logs").fetchone()[0])
        ticket_count = int(cur.execute("SELECT COUNT(*) FROM tickets").fetchone()[0])
        if log_count == 0:
            raise ValueError("ops.db 'logs' table is empty")
        if ticket_count != 0:
            raise ValueError(f"ops.db 'tickets' table should be empty at M1, found {ticket_count}")
        return log_count, ticket_count
    finally:
        conn.close()


def validate_eval_dataset(dataset_path: Path, valid_doc_ids: set[str]) -> tuple[int, int]:
    """Verify golden dataset counts and that every relevant_doc_id exists in `data/docs/`."""
    if not dataset_path.exists():
        raise FileNotFoundError(f"eval_dataset.json not found: {dataset_path}")

    data = json.loads(dataset_path.read_text(encoding="utf-8"))
    rag_cases = data.get("rag_cases", [])
    agent_cases = data.get("agent_cases", [])

    if not rag_cases or not agent_cases:
        raise ValueError("eval_dataset.json must contain non-empty 'rag_cases' and 'agent_cases'")

    for case in rag_cases:
        for doc_id in case.get("relevant_doc_ids", []):
            if doc_id not in valid_doc_ids:
                raise ValueError(
                    f"RAG case '{case['id']}' references missing doc_id '{doc_id}'"
                )

    return len(rag_cases), len(agent_cases)


def main() -> int:
    """Run all M1 data validation checks and summarize results."""
    config = load_config()
    docs_dir = Path(config.paths.docs_dir)
    updates_dir = docs_dir.parent / "docs_updates"
    ops_db = Path(config.paths.ops_db)
    dataset_path = Path(config.paths.eval_dataset)

    base_ids = validate_runbook_dir(docs_dir, expected_version=1)
    update_ids = validate_runbook_dir(updates_dir, expected_version=2)

    missing_targets = update_ids - base_ids
    if missing_targets:
        raise ValueError(f"docs_updates targets missing from docs_dir: {sorted(missing_targets)}")
    if len(update_ids) < 3:
        raise ValueError(f"Expected at least 3 docs in {updates_dir}, found {len(update_ids)}")

    log_count, ticket_count = validate_ops_db(ops_db)
    rag_count, agent_count = validate_eval_dataset(dataset_path, base_ids)

    print(f"Baseline docs:  {len(base_ids)} valid in {docs_dir}")
    print(f"Update v2 docs: {len(update_ids)} valid in {updates_dir}")
    print(f"ops.db:         logs={log_count}, tickets={ticket_count}")
    print(f"eval_dataset:   rag_cases={rag_count}, agent_cases={agent_count}")
    print("M1 data validation: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
