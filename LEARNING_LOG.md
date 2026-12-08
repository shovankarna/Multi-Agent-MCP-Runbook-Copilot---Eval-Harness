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

---

## M1 — Corpus and ops data
- **Status:** Complete (6/6 — M1 checkpoint passed)
- **What was built:**
  - `scripts/m1_corpus_specs.py`: 40 baseline runbook specs across 8 services (`payments`, `api-gateway`, `auth`, `postgres`, `redis`, `queue-worker`, `search`, `cdn`) + 4 v2 update specs, with deliberate near-duplicates and overlapping vocabulary.
  - `scripts/m1_generate_corpus.py`: Resumable LLM corpus generator writing deterministic YAML front matter + validated 4-heading Markdown bodies into `data/docs/` (40 files) and `data/docs_updates/` (4 files).
  - `scripts/m1_seed_ops_db.py`: SQLite seeder creating `data/ops.db` with 29 realistic log rows aligned to the runbooks and an empty `tickets` table.
  - `data/eval_dataset.json`: 25 golden cases (15 RAG cases including near-duplicates, multi-doc, and 1 unanswerable case; 10 agent cases covering `ops`, `knowledge`, and combined workflows).
  - `scripts/m1_validate_data.py` & `tests/test_m1_data_validation.py`.
- **What was learned:**
  - Generating YAML front matter deterministically in Python while letting the LLM write only the Markdown body guarantees strict `doc_id`, `version`, and schema consistency across 44 files.
  - Resumable file-skipping in the generator avoids wasted API calls if a batch is interrupted, and makes growing the corpus later as simple as appending new `RunbookSpec` entries.
- **What broke / surprised us:**
  - Missing `version=1` keyword args in 3 `RunbookSpec` entries caught immediately on first import; fixed and verified `len == 40`.
  - Sequential generation across 43 remaining docs took ~19m39s across `google/gemma-4-31b-it:free` and `nvidia/nemotron-3.5-super-vl:free` (switching seamlessly when Gemma rate-limited).
  - Full manual/line-by-line review of all 44 generated runbooks found zero gibberish, zero missing log markers, and **5 subtle technical inaccuracies** (inverted Elasticsearch disk watermark percentage in `rb-search-shard-unassigned`, invalid Redis `CONFIG SET oauth_state_ttl` in `rb-auth-oauth-callback-state`, `kubectl rollout pause` used instead of scaling consumers to 0 in `rb-queue-worker-dlq-spike` and `rb-payments-ledger-mismatch`, and an unguarded `DEL webhook_dispatcher:dlq` in `rb-payments-webhook-timeouts`); fixed only those 5 files.
