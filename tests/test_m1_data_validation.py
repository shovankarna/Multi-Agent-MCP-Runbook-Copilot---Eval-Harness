# tests/test_m1_data_validation.py: Verifies M1 corpus files, `ops.db` schema/data,
# and `eval_dataset.json` cross-references, plus synthetic negative validation cases.

from __future__ import annotations

from pathlib import Path

import pytest

from host.config import DEFAULT_CONFIG_PATH, load_config
from scripts.m1_validate_data import (
    validate_eval_dataset,
    validate_ops_db,
    validate_runbook_dir,
)


def test_m1_checkpoint_artifacts_valid() -> None:
    """Verify the generated corpus, updates, ops.db, and golden dataset satisfy M1."""
    cfg = load_config(DEFAULT_CONFIG_PATH)
    docs_dir = Path(cfg.paths.docs_dir)
    updates_dir = docs_dir.parent / "docs_updates"

    base_ids = validate_runbook_dir(docs_dir, expected_version=1)
    assert len(base_ids) >= 40

    update_ids = validate_runbook_dir(updates_dir, expected_version=2)
    assert len(update_ids) >= 3
    assert update_ids.issubset(base_ids)

    log_count, ticket_count = validate_ops_db(Path(cfg.paths.ops_db))
    assert log_count >= 20
    assert ticket_count == 0

    rag_count, agent_count = validate_eval_dataset(Path(cfg.paths.eval_dataset), base_ids)
    assert rag_count == 15
    assert agent_count == 10


def test_validate_runbook_rejects_mismatched_doc_id(tmp_path) -> None:
    """Verify validator rejects runbooks whose front-matter doc_id != filename."""
    bad = tmp_path / "rb-example.md"
    bad.write_text(
        "---\n"
        "doc_id: rb-wrong-name\n"
        "service: payments\n"
        "title: Example\n"
        "severity: high\n"
        "version: 1\n"
        "status: active\n"
        "last_reviewed: 2026-01-01\n"
        "---\n\n"
        "## Symptoms\nx\n## Diagnosis\ny\n## Resolution\nz\n## Escalation\nw\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="does not match filename stem"):
        validate_runbook_dir(tmp_path, expected_version=1)


def test_validate_eval_dataset_rejects_missing_doc_id(tmp_path) -> None:
    """Verify dataset validator catches relevant_doc_ids pointing to nonexistent files."""
    ds = tmp_path / "eval.json"
    ds.write_text(
        '{"rag_cases": [{"id": "r1", "question": "q", "relevant_doc_ids": ["rb-missing"], "reference_answer": "a"}], '
        '"agent_cases": [{"id": "a1", "task": "t", "expected_agents": ["ops"], "expected_tools": ["query_logs"]}]}',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="rb-missing"):
        validate_eval_dataset(ds, {"rb-payments-timeouts"})
