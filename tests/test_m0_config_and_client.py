# tests/test_m0_config_and_client.py: Unit tests for M0 config validation and
# OpenRouter fallback behavior (runs offline without an API key).

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from openai import RateLimitError
from pydantic import ValidationError

from host.config import DEFAULT_CONFIG_PATH, get_api_key, load_config
from host.llm_client import OpenRouterClient


def _make_completion(
    content: str | None = "ok",
    model: str = "mock-model",
    tool_calls: list[SimpleNamespace] | None = None,
) -> SimpleNamespace:
    """Build a minimal fake OpenAI ChatCompletion response object for unit tests."""
    message = SimpleNamespace(content=content, tool_calls=tool_calls or [])
    choice = SimpleNamespace(message=message)
    usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5)
    return SimpleNamespace(choices=[choice], model=model, usage=usage)


def _make_tool_call(name: str, raw_args: str, call_id: str = "call_1") -> SimpleNamespace:
    """Build a minimal fake OpenAI tool_call object."""
    return SimpleNamespace(
        id=call_id,
        function=SimpleNamespace(name=name, arguments=raw_args),
    )


def test_load_default_config_is_valid() -> None:
    """Verify the repository config.yaml loads and passes Pydantic validation."""
    cfg = load_config(DEFAULT_CONFIG_PATH)
    assert cfg.llm.provider == "openrouter"
    assert len(cfg.llm.models.agent) >= 1
    assert cfg.retrieval.chunk_overlap < cfg.retrieval.chunk_size


def test_config_rejects_overlap_not_smaller_than_chunk_size(tmp_path) -> None:
    """Verify invalid chunking settings fail validation immediately."""
    bad_yaml = DEFAULT_CONFIG_PATH.read_text(encoding="utf-8").replace(
        "chunk_overlap: 50", "chunk_overlap: 500"
    )
    bad_file = tmp_path / "bad_config.yaml"
    bad_file.write_text(bad_yaml, encoding="utf-8")

    with pytest.raises(ValidationError, match="chunk_overlap"):
        load_config(bad_file)


def test_get_api_key_reads_env_and_fails_when_missing(monkeypatch, tmp_path) -> None:
    """Verify get_api_key resolves the configured env var and errors when empty."""
    cfg = load_config(DEFAULT_CONFIG_PATH)
    empty_env = tmp_path / ".env"
    empty_env.write_text("", encoding="utf-8")

    monkeypatch.delenv(cfg.llm.api_key_env, raising=False)
    with pytest.raises(RuntimeError, match=cfg.llm.api_key_env):
        get_api_key(cfg, env_file=empty_env)

    monkeypatch.setenv(cfg.llm.api_key_env, "sk-test-123")
    assert get_api_key(cfg, env_file=empty_env) == "sk-test-123"


def test_fallback_on_malformed_tool_call_json() -> None:
    """Verify client falls back to model 2 when model 1 returns invalid tool JSON."""
    cfg = load_config(DEFAULT_CONFIG_PATH)
    cfg.llm.models.agent = ["bad-model", "good-model"]

    mock_openai = MagicMock()
    mock_openai.chat.completions.create.side_effect = [
        _make_completion(
            content=None,
            model="bad-model",
            tool_calls=[_make_tool_call("lookup_runbook", "{bad json")],
        ),
        _make_completion(
            content=None,
            model="good-model",
            tool_calls=[_make_tool_call("lookup_runbook", '{"service": "payments"}')],
        ),
    ]

    client = OpenRouterClient(cfg, api_key="sk-test", client=mock_openai)
    resp = client.complete(role="agent", messages=[{"role": "user", "content": "hi"}])

    assert resp.requested_model == "good-model"
    assert resp.actual_model == "good-model"
    assert resp.attempts == ["bad-model", "good-model"]
    assert resp.tool_calls[0].arguments == {"service": "payments"}


def test_fallback_after_rate_limit_retries(monkeypatch) -> None:
    """Verify transient RateLimitErrors retry max_retries times, then fall back."""
    cfg = load_config(DEFAULT_CONFIG_PATH)
    cfg.llm.models.agent = ["rate-limited-model", "backup-model"]
    cfg.llm.max_retries = 2

    # Avoid sleeping during unit tests.
    monkeypatch.setattr("host.llm_client.time.sleep", lambda _: None)

    rate_err = RateLimitError(
        message="429",
        response=MagicMock(status_code=429, headers={}),
        body=None,
    )
    mock_openai = MagicMock()
    mock_openai.chat.completions.create.side_effect = [
        rate_err,
        rate_err,
        _make_completion(content="ok from backup", model="backup-model"),
    ]

    client = OpenRouterClient(cfg, api_key="sk-test", client=mock_openai)
    resp = client.complete(role="agent", messages=[{"role": "user", "content": "hi"}])

    assert resp.requested_model == "backup-model"
    assert resp.content == "ok from backup"
    assert resp.attempts == ["rate-limited-model", "rate-limited-model", "backup-model"]
