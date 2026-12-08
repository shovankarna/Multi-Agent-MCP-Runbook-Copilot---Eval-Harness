# Learning Log

A running log of what was built, what was learned, and what broke at each milestone (Section 10.1).

---

## M0 — Setup
- **Status:** Complete (7/7 — M0 checkpoint passed)
- **What was built:**
  - `pyproject.toml`, `.python-version` (3.12), `.gitignore`, `.env.example`
  - `config.yaml` with Pydantic validation in `host/config.py`
  - `host/llm_client.py` (`OpenRouterClient` with ordered fallback chains, retries on transient errors, and `MalformedToolCallError` fallback)
  - `scripts/m0_check_llm.py`, `scripts/m0_smoke_tools.py`, and `tests/test_m0_config_and_client.py`
- **What was learned:**
  - OpenRouter's `openrouter/free` router dynamically picks a free model supporting `tools` (routed to `nvidia/nemotron-3-ultra-550b-a55b:free` in our smoke test) and reports the actual model used in `response.model`.
  - Our fallback chain worked immediately under real conditions: when `google/gemma-4-26b-a4b-it:free` returned 429s, `OpenRouterClient` automatically failed over to `nvidia/nemotron-3.5-lightning:free`.
  - `nvidia/nemotron-3.5-lightning:free` passed tool calling (`lookup_runbook(service="payments")`) in `917.8 ms` (`311/41` tokens).
- **What broke / surprised us:**
  - Running `uv run python scripts/m0_check_llm.py` initially raised `ModuleNotFoundError: No module named 'host'` because direct script execution puts `scripts/` on `sys.path[0]` instead of the repo root. Fixed by prepending the repo root to `sys.path` in the script entrypoints.
  - `google/gemma-4-26b-a4b-it:free` returned upstream HTTP `429 - Provider returned error` on both live checks, so we reordered `config.yaml` to put `nvidia/nemotron-3.5-lightning:free` first for `agent`.
