# Project Details: Multi-Agent MCP Runbook Copilot & Eval Harness

*Status: Ready for build (v1.0). This is a guideline, not a contract. Anything here can change when we learn something.*

## Instructions for the AI builder (read first)

You are helping a developer build this project to learn. Understanding matters more than speed. Treat this document as the plan and the guardrails. It is a guideline, so if something here looks wrong or outdated, say so and propose a change instead of silently deviating.

1. **Start by replying with a short summary** (about 5 lines) of the project and your plan for M0 only. Do not write code until the developer says go.
2. **Build one milestone at a time (section 10.3), starting at M0.** Never build, scaffold, or stub a later milestone. Follow the loop in 10.1, stop at the checkpoint in 10.4, and wait for the developer's go-ahead.
3. **Comment the code as specified in 10.2.** The developer will read every file in order to learn from it.
4. **Keep everything configurable.** Model names, embedding model, chunk size, top\_k, paths, and agent mode live in `config.yaml` (9.1). Never hardcode them. Secrets, such as the OpenRouter API key, come from environment variables or a git-ignored `.env` file.
5. **Use the tech stack in section 6.** Python 3.11+ with free and open-source tools. Ask before adding any dependency, and say why it is needed.
6. **Never invent results.** Metrics, latencies, and token counts come from running the code. If something was not run, say so.
7. **Be direct about problems.** If a model, library, or approach is not working, explain why and offer options. Do not paper over failures.
8. **Open questions (section 14) are decided at the milestone named there.** When one comes up, ask the developer with a short recommendation.
9. **Calibrate explanations.** The developer has solid general programming skills and wants to learn MCP, agent orchestration, RAG, and LLM behavior in depth. Explain AI-specific concepts and the reasoning behind each design choice, and skip basic programming explanations.

## 1. Purpose of this document

This document describes what we are building, why, how, and with which tools, so we can settle open questions before writing code. It is a living guide. When a decision changes, update the relevant section and add a line to the Decision Log (section 13).

## 2. Project in one paragraph

A local-first AI operations assistant built on the Model Context Protocol (MCP). It answers incident-triage questions from a runbook knowledge base and can inspect service logs and open tickets. Capabilities live in two independent MCP servers; reasoning lives in an agent host. The distinguishing feature is an automated evaluation harness that measures retrieval quality, answer grounding, agent task completion, latency, and token cost, so every design choice (hybrid vs vector retrieval, single agent vs supervisor, baseline vs optimized) is backed by numbers.

## 3. Goals and non-goals

### Goals

1. Learn MCP deeply: tools, resources, prompts, and both stdio and Streamable HTTP transports.
2. Learn RAG end to end: chunking, embeddings, dense and sparse search, rank fusion, how to tell whether retrieval worked, and how to keep the index correct as documents change.
3. Learn evaluation: IR metrics, LLM-as-judge, deterministic checks, and honest reporting.
4. Learn AI agent orchestration by building a single agent first, then a supervisor multi-agent system, and comparing the two with data.
5. Learn how LLMs behave in practice: tool calling, structured output, prompting, and failure modes, using models through OpenRouter.
6. Understand every component. The code is written with AI help, so each section must be small and commented enough that the builder can explain what it does and why.
7. End with a repo and results tables that show what each design choice changed.

### Non-goals

- Production-grade deployment, auth, multi-tenancy, or a polished UI.
- Claiming domain portability without demonstrating a second domain.
- Statistical significance. With a small golden set, results are indicative, and we say so.
- Squeezing out the last point of accuracy. Measurement matters more than the score.

## 4. The problem we are addressing

- **Tightly coupled tools:** most prototype agents hardcode tool integrations into the app. MCP decouples them so tools can be inspected, reused, and swapped across transports.
- **Vibe-check engineering:** teams ship RAG and agent workflows without knowing whether retrieval found the right documents, whether citations are real, or what multi-agent routing costs in latency and tokens.

## 5. System architecture

Three layers: **Host** (reasoning), **MCP servers** (capabilities), **Telemetry and eval** (measurement).

```
User query
   |
   v
+---------------------------+
|  Agent Host               |
|  Mode A: Single agent     |
|  Mode B: Supervisor +     |
|          Knowledge + Ops  |
+------+--------------+-----+
       | MCP client   | MCP client
       v              v
+-------------+  +-------------+
| kb-mcp      |  | ops-mcp     |
| Streamable  |  | STDIO       |
| HTTP        |  | subprocess  |
+------+------+  +------+------+
       |                |
  Chroma + BM25     SQLite (logs,
  + Markdown docs   tickets)

Telemetry wrapper -> traces.jsonl + telemetry.db
Eval harness      -> golden dataset -> report card
```

### 5.1 Agent host

Two modes, switchable by config, so we can compare them:

- **Mode A, single agent (baseline):** one LLM agent with all MCP tools available.
- **Mode B, supervisor multi-agent:** a Supervisor plans, delegates, and synthesizes, and never calls MCP tools directly. A Knowledge Agent talks only to kb-mcp. An Ops Agent talks only to ops-mcp.

Why both: the single agent is the simplest way to learn the agent loop and tool calling. The supervisor is where orchestration is learned: delegation, handoffs, scoped tool access, state passing, and routing failures. Building both lets the eval show what the supervisor adds and what it costs. We build the supervisor by hand in plain langgraph first, then compare it with the prebuilt `langgraph-supervisor` helper, because the helper hides the mechanics we want to understand.

### 5.2 kb-mcp-server (Streamable HTTP)

- **Tool** `search_docs(query, top_k)`: hybrid retrieval returning chunks with `doc_id`, score, and text.
- **Resource** `doc://{doc_id}`: full Markdown runbook on demand.
- **Prompts**: `strict_citation_answer` and `incident_triage`, discovered through `prompts/list`.

### 5.3 ops-mcp-server (STDIO)

- **Tool** `query_logs(service_name)`: returns recent log entries from SQLite.
- **Tool** `create_ticket(title, severity, root_cause)`: inserts a ticket row into SQLite.

### 5.4 Discovery and telemetry

- On startup, MCP clients run `initialize`, `tools/list`, `resources/list`, and `prompts/list`, and convert discovered JSON Schemas into LLM-callable tools.
- A thin wrapper logs raw JSON-RPC payloads to `traces.jsonl`.
- Per turn, we record `input_tokens`, `output_tokens`, `llm_latency_ms`, and `mcp_tool_latency_ms` into `telemetry.db` (SQLite), tagged by agent and tool.

## 6. Tech stack

Principle: free and open source wherever possible. Paid usage is limited to OpenRouter, ideally on free or very cheap models.

| Layer | Choice | Notes |
| --- | --- | --- |
| Language | Python 3.11+ | MCP SDK, langgraph, and the eval ecosystem are Python-native. This is a deliberate exception to our usual Java default. |
| MCP | Official `mcp` Python SDK (FastMCP) | MCP Inspector for manual debugging. |
| Agent orchestration | `langgraph`, `langchain-mcp-adapters`, later `langgraph-supervisor` | Adapters convert MCP tools to LangChain tools. The supervisor is hand-built first (M7), then compared with the prebuilt helper. |
| LLM access | OpenRouter (OpenAI-compatible API) | Model names live in `config.yaml` as ordered lists, one list per role, with fallback. |
| Embeddings | `sentence-transformers` with `BAAI/bge-small-en-v1.5` | Free, small, runs on CPU in-process, no server to install. The model name is a config value, so it can be swapped. |
| Vector store | ChromaDB (persistent local client) | Installs with pip, no server. Kept behind a small interface so `sqlite-vec` or FAISS could replace it. |
| Sparse search | `rank-bm25` | Pure Python. |
| Operational data | SQLite | Logs, tickets, telemetry. |
| Config and schemas | YAML + Pydantic | Validated config. |
| Eval | Pure Python + LLM-as-judge | IR metrics are our own small, testable code. |
| Reporting | pandas + matplotlib, results as Markdown tables | Charts and tables go straight into the README. |
| Testing and tooling | pytest, ruff, `uv` or poetry | Basic hygiene. |

### 6.1 Model strategy on OpenRouter

- **Models live in config.** `config.yaml` holds an ordered list of models per role (agent, judge). One entry means one model, N entries means a fallback chain: the client tries the first model and moves to the next on an error, a rate limit, or a malformed tool call. We write this small fallback client ourselves, which is a useful exercise.
- **Agent models:** need reliable tool calling. Start with capable free or low-cost models from OpenRouter's catalog. Availability and free-tier limits change often, so we check the current list at M0.
- **Judge model:** should be at least as strong as the agent model, and ideally a different model family, to reduce self-preference bias. Judge calls are fewer, so a slightly stronger paid model is affordable.
- **Rate limits:** free models are rate-limited. The eval harness needs retry with backoff and response caching so reruns do not burn quota.
- **Reproducibility:** pin model names, set temperature to 0 where possible, and record which model in the chain actually answered each call, since a fallback changes results. Put the model name and date in every report.

## 7. Algorithms and techniques

### 7.1 Retrieval

1. **Chunking:** split Markdown by headings first, then by size with small overlap. Chunk size and overlap are tunable parameters and an experiment candidate.
2. **Dense retrieval:** embed chunks, search by cosine similarity.
3. **Sparse retrieval:** BM25 over tokenized chunks.
4. **Reciprocal Rank Fusion (RRF):** merge both ranked lists with `score(d) = sum over lists of 1 / (k + rank(d))`, with k around 60. RRF needs no score normalization, which is why it is a good default.
5. **Experiment:** vector-only vs BM25-only vs hybrid RRF.

### 7.2 Agent orchestration

- **Single agent:** ReAct-style loop with tool calling.
- **Supervisor:** hierarchical routing where the Supervisor hands off to specialists via handoff tools, and specialists return results to the Supervisor.

### 7.3 Evaluation metrics

**Retrieval (deterministic):** Recall@K, Precision@K, MRR, and NDCG@K, computed against ground-truth `doc_id` labels.

**Generation and grounding:**

- *Retrieval relevance:* LLM judge scores whether retrieved chunks address the query.
- *Faithfulness:* LLM judge checks each claim in the answer against the retrieved context.
- *Citation accuracy:* a regex confirms every cited `[doc_id]` is in the retrieved set, and a judge confirms the cited doc supports the claim.

**Agent task completion (deterministic where possible):**

- Supervisor routed to the expected specialist(s).
- Expected MCP tools were called with valid arguments.
- Expected side effect occurred, for example a valid ticket row in SQLite.

**Cost and latency:** per-agent and per-tool token and latency breakdowns from `telemetry.db`.

### 7.4 Judge rubrics

Judge prompts use short, explicit rubrics with a fixed scoring scale and a required one-sentence justification, and return JSON. We spot-check a sample of judge outputs by hand to see whether the judge is trustworthy.

### 7.5 Ingestion, versioning, and re-indexing

The index must stay correct when documents change. We build ingestion twice on purpose: a simple full index in M2, then the incremental version in M2b.

1. **Content hash:** each doc gets a SHA-256 hash of its normalized text. The hash, `doc_id`, and `version` are recorded in an `ingested_docs` manifest table in SQLite.
2. **Idempotent ingestion:** a doc whose hash matches the manifest is skipped. Running ingestion twice changes nothing, with no duplicate chunks and no re-embedding cost.
3. **Deterministic chunk IDs:** chunk IDs are built from `doc_id`, `version`, and chunk position, so a retry upserts instead of duplicating.
4. **Versioning:** if a doc's hash changed, the new content is indexed as a new version and the old version is marked `superseded`. A deleted file is marked `deleted`.
5. **Search sees only active versions.** Superseded chunks stay in the store for history and debugging, but retrieval filters them out. Traces record the version of every retrieved chunk, so a wrong answer can be traced to the exact version it came from.
6. **Why it matters:** stale chunks make the system answer from outdated runbooks, and re-embedding everything on every change wastes time and money.

## 8. Data plan

- **Doc corpus:** we have no existing docs, so the corpus is mostly synthetic. Plan: generate about 40 runbooks with an LLM from a fixed template, for a fictional set of about 8 services (for example API gateway, auth, payments, Postgres, Redis, queue worker, search, CDN). Deliberately include near-duplicates, overlapping vocabulary, and a few outdated or contradictory docs, so retrieval is not trivial. Review each doc by hand for correctness and for consistency with the seeded logs. Optionally adapt a handful of real public runbooks (GitLab's public runbooks and OpenShift's alert runbooks exist) after checking each repo's license. Public postmortem collections such as danluu/post-mortems are lists of links to company blog posts, not downloadable text, so they are inspiration for scenarios, not a corpus.
- **Ops database:** a script seeds SQLite with realistic service logs (several services, timestamps, error patterns that match the runbooks) and an empty tickets table.
- **Licensing:** generated docs are ours. Any public document we adapt keeps its source and license noted in the repo.
- **Golden dataset (`data/eval_dataset.json`):** 25 cases to start.
  - 15 RAG questions, each with ground-truth `doc_id`s and a reference answer.
  - 10 agent tasks, each with expected routing, expected tool calls, and expected side effects.
  - Include a few adversarial cases: ambiguous queries, questions with no answer in the corpus, and near-duplicate runbooks.
  - Grow the set later if time allows. More cases are the cheapest way to strengthen results.

## 9. Repository layout (proposed)

```
mcp-runbook-copilot/
  README.md
  PROJECT_DETAILS.md
  config.yaml
  pyproject.toml
  data/
    docs/                 # Markdown runbooks
    docs_updates/         # revised versions used to test re-indexing
    ops.db
    eval_dataset.json
  servers/
    kb_server/            # Streamable HTTP
    ops_server/           # STDIO
  host/
    mcp_clients.py        # discovery + schema conversion
    single_agent.py
    supervisor.py
    telemetry.py
  retrieval/
    chunking.py
    dense.py
    sparse.py
    fusion.py
    ingest.py             # incremental ingestion + versioning
    manifest.py           # tracks doc versions and content hashes
  eval/
    metrics_ir.py
    judge.py
    citations.py
    task_checks.py
    run_eval.py
    report.py
  results/                # reports, charts, traces
  tests/
```

### 9.1 config.yaml (initial shape)

Every tunable value lives here. Model IDs are filled in at M0.

```yaml
llm:
  provider: openrouter
  base_url: https://openrouter.ai/api/v1
  api_key_env: OPENROUTER_API_KEY   # name of the env var, never the key itself
  # Ordered lists: the first model is tried first. One entry = one model.
  # Several entries = fallback chain (on error, rate limit, or bad tool call).
  models:
    agent:
      - "<model-id-1>"
    judge:
      - "<model-id-1>"
    generator:                      # used by the corpus generator in M1
      - "<model-id-1>"
  temperature: 0
  max_retries: 3
  timeout_seconds: 60

embeddings:
  model: BAAI/bge-small-en-v1.5     # sentence-transformers model name
  device: cpu

retrieval:
  mode: hybrid                      # vector | bm25 | hybrid
  top_k: 5
  chunk_size: 500                   # characters, approximate
  chunk_overlap: 50
  rrf_k: 60

ingestion:
  hash_algorithm: sha256
  search_active_only: true          # superseded versions stay stored but are not searched

agent:
  mode: single                      # single | supervisor
  max_steps: 8

kb_server:
  host: 127.0.0.1
  port: 8001

paths:
  docs_dir: data/docs
  ops_db: data/ops.db
  vector_store_dir: data/chroma
  eval_dataset: data/eval_dataset.json
  telemetry_db: results/telemetry.db
  traces: results/traces.jsonl
```

### 9.2 Data formats

**Runbook (Markdown with front matter).** The `doc_id` matches the file name without the extension, and it is the ID used in citations like `[rb-payments-timeouts]` and in the golden dataset. The version field is bumped by hand when a doc is revised. The content hash is computed by ingestion, never written by hand.

```markdown
---
doc_id: rb-payments-timeouts
service: payments
title: Payment gateway timeouts
severity: high
version: 1
status: active
last_reviewed: 2026-01-15
---
## Symptoms
## Diagnosis
## Resolution
## Escalation
```

**SQLite tables in `data/ops.db`:**

- `logs`: `id`, `timestamp`, `service`, `level`, `message`, `trace_id`.
- `tickets`: `id`, `created_at`, `title`, `severity` (low, medium, high, critical), `root_cause`, `status` (default `open`).
- `ingested_docs` (ingestion manifest): `doc_id`, `version`, `content_hash`, `status` (active, superseded, deleted), `indexed_at`.

**Golden dataset (`data/eval_dataset.json`):**

```json
{
  "rag_cases": [
    {
      "id": "rag-001",
      "question": "Payments are timing out. What should I check first?",
      "relevant_doc_ids": ["rb-payments-timeouts"],
      "reference_answer": "..."
    }
  ],
  "agent_cases": [
    {
      "id": "agent-001",
      "task": "Check recent payments logs and open a ticket if you find the root cause.",
      "expected_agents": ["ops"],
      "expected_tools": ["query_logs", "create_ticket"],
      "expected_side_effect": {"table": "tickets", "min_rows": 1}
    }
  ]
}
```

## 10. Build approach and milestones

The point of this project is understanding, so we build it as a sequence of small sections, one at a time. The code is written with AI assistance, and the rules below keep the process structured and the code readable.

### 10.1 Working agreement for AI-assisted building

1. **One section at a time.** The AI builds only the current milestone and then stops. It does not scaffold or stub later milestones.
2. **Every section follows the same loop.** Before coding, explain in plain words what we are building, why, and how it fits the system. Then build in small files. After coding, walk through what was built. Then show how to run and check it, give 3 to 5 self-check questions, and wait for the go-ahead.
3. **Move on only when the section runs and you can explain it in your own words.** If something is unclear, we stay on the section.
4. **No unrequested extras.** No extra features, abstractions, or dependencies without discussion. A new library comes with a short explanation of why we need it.
5. **Keep a `LEARNING_LOG.md`.** After each section, a short note: what was built, what was learned, what broke.
6. **When something breaks, explain the failure and the fix,** not just the patch.

### 10.2 Code commenting standard

- Every file starts with a header comment: what the file does, where it fits in the system, and what calls it.
- Every function and class has a docstring covering its purpose, inputs, outputs, and why it exists in this form.
- Inline comments explain the why and the non-obvious steps, not a restatement of the code.
- Tricky logic (RRF, NDCG, handoffs, judge prompts) gets a short worked example in the comment.
- Where a design choice was made, a `Why:` comment names the alternative we did not take.
- Protocol steps (MCP `initialize`, `tools/list`, tool calls, handoffs) are commented with what message is sent and what comes back.
- Config values are commented with what changes if the value changes.

### 10.3 Milestones

| # | Section | What gets built | What you learn |
| --- | --- | --- | --- |
| M0 | Setup | Repo, environment, OpenRouter key check, config skeleton | Project structure, config handling, calling LLMs through OpenRouter |
| M1 | Corpus and ops data | A corpus generator script (LLM through OpenRouter, fixed template), generated and reviewed runbooks, seeded SQLite, draft golden dataset | What good test data looks like, and why corpus quality drives eval results |
| M2 | Retrieval core | Chunking, dense search, BM25, RRF in plain Python, no MCP yet | How RAG retrieval works without any framework |
| M2b | Incremental ingestion and versioning | Content hashing, an ingestion manifest in SQLite, deterministic chunk IDs, add/update/delete detection, superseded versions kept but not searched | Idempotent ingestion, document versioning, incremental re-indexing, and why a stale index gives wrong answers |
| M3 | Retrieval eval | Recall@K, Precision@K, MRR, NDCG@K, first real numbers | How to measure retrieval, and vector vs BM25 vs hybrid |
| M4 | MCP servers | kb-mcp (HTTP) and ops-mcp (STDIO), tested with MCP Inspector | MCP primitives and transports |
| M5 | Single agent and telemetry | MCP clients, dynamic discovery, tool calling, token and latency logging | The agent loop, tool schemas, and what each call costs |
| M6 | Generation eval | Faithfulness, citation accuracy, relevance judging | LLM-as-judge, grounding, and hallucination checks |
| M7 | Supervisor mode | Hand-built langgraph supervisor, Knowledge and Ops agents, handoffs, task-completion checks, then a comparison with `langgraph-supervisor` | Multi-agent orchestration, state, routing failures, and single vs supervisor tradeoffs |
| M8 | Optimization | Tighter tool descriptions, chunking tuning, search caching, rerun of the eval | Where tokens and latency go, and what actually helps |
| M9 | Write-up | README, architecture diagram, results tables, limitations, learning log | Explaining the system clearly |

**Pace:** there is no cut line. Every section is in scope, including the supervisor and optimization, because agent orchestration is a primary learning goal. The order matters: measurement comes before added complexity, so we always know whether a change helped.

### 10.4 Milestone checkpoints

A milestone is finished only when its checkpoint is met and the developer can explain the section.

| # | Done when |
| --- | --- |
| M0 | A script loads and validates `config.yaml`, reads the API key from the environment, sends one test prompt to OpenRouter through the fallback client, and prints which model answered. A second script runs a tool-calling smoke test against each configured agent model. |
| M1 | About 40 reviewed runbooks following the template are in `data/docs`. At least 3 of them also have a revised version in `data/docs_updates`, kept aside to test re-indexing. `data/ops.db` is seeded with logs and an empty tickets table. A draft golden dataset of 25 cases exists, and every `relevant_doc_id` in it points to a real file. |
| M2 | One function takes a query and returns the top-k chunks in all three modes (vector, BM25, hybrid). A simple full-index ingestion builds the index. Unit tests cover chunking and RRF, including a hand-computed RRF example. |
| M2b | Running ingestion twice changes nothing (no new chunks, no re-embedding). Editing one doc re-indexes only that doc and marks its old version superseded. Deleting a file removes it from search. Search returns only active versions. Unit tests cover each of these cases. |
| M3 | A script reports Recall@K, Precision@K, MRR, and NDCG@K for each mode over the 15 RAG cases. The metric functions have unit tests with hand-checked values. |
| M4 | Both servers start. MCP Inspector lists the tools, resources, and prompts and can call each tool. kb-mcp runs over Streamable HTTP and ops-mcp over STDIO. |
| M5 | The single agent answers a question using tools discovered from the MCP servers. A run writes `traces.jsonl` and `telemetry.db` rows with token counts and latencies. |
| M6 | The eval reports retrieval relevance, faithfulness, and citation accuracy for the 15 RAG cases, and a manual spot-check of judge outputs is recorded. |
| M7 | Supervisor mode runs the 10 agent tasks through the task-completion checks (routing, tools, side effects). Single vs supervisor results appear in one comparison table. |
| M8 | Each optimization is applied separately, with before and after numbers in a baseline vs optimized table. |
| M9 | The README has the architecture diagram, setup steps, results tables, and limitations. `LEARNING_LOG.md` is complete. |

### 10.5 Section progress tracker

Use this checklist to track completion and progress for each section (`[x]` = done, `[ ]` = pending). Add, split, or check off sub-steps underneath each section as we build.

- [x] **M0 — Setup** *(Status: Done | Progress: 7/7)*
  - [x] Confirm Python 3.11+ environment, package manager, and minimal M0 dependencies
  - [x] Settle Open Question #1 (select OpenRouter `agent`, `judge`, and `generator` model lists)
  - [x] Create repo skeleton (`pyproject.toml`, `.gitignore`, `.env` template, `LEARNING_LOG.md`)
  - [x] Implement `config.yaml` and Pydantic config loader/validator
  - [x] Implement OpenRouter fallback client + basic prompt test script + tool-calling smoke test script
  - [x] Run live OpenRouter checks (`m0_check_llm.py` and `m0_smoke_tools.py`) and reorder `agent` chain based on results
  - [x] Complete M0 self-check questions and confirm go-ahead for M1

- [x] **M1 — Corpus and ops data** *(Status: Done | Progress: 6/6)*
  - [x] Settle Open Question #2 (40 synthetic runbooks across 8 services + 4 updates; no external public runbooks for now; extensible anytime)
  - [x] Build LLM corpus generator script using fixed runbook template
  - [x] Generate and spot-review 40 runbooks in `data/docs` + 4 revised v2 docs in `data/docs_updates`
  - [x] Seed `data/ops.db` with service logs (29 rows) and empty `tickets` table
  - [x] Create draft golden dataset (`data/eval_dataset.json`, 25 cases) and validate `relevant_doc_id` references
  - [x] Developer review of sample docs, update `LEARNING_LOG.md` sign-off, and pass M1 self-check

- [ ] **M2 — Retrieval core** *(Status: Not started | Progress: 0/5)*
  - [ ] Implement heading-first Markdown chunker with size/overlap (`retrieval/chunking.py`)
  - [ ] Implement dense retrieval with ChromaDB + `bge-small-en-v1.5` (`retrieval/dense.py`) and sparse BM25 (`retrieval/sparse.py`)
  - [ ] Implement Reciprocal Rank Fusion (`retrieval/fusion.py`) and full-index ingestion
  - [ ] Write unit tests for chunking and RRF (including hand-computed RRF example)
  - [ ] Run checks, update `LEARNING_LOG.md`, and pass M2 self-check

- [ ] **M2b — Incremental ingestion and versioning** *(Status: Not started | Progress: 0/5)*
  - [ ] Implement SQLite `ingested_docs` manifest (`retrieval/manifest.py`) with SHA-256 content hashing
  - [ ] Implement deterministic chunk IDs and add/update/delete detection (`retrieval/ingest.py`)
  - [ ] Mark old versions `superseded`/`deleted` and filter search (Chroma + BM25) to `active` only
  - [ ] Write unit tests for idempotency, editing a doc, deleting a doc, and active-only search
  - [ ] Run checks, update `LEARNING_LOG.md`, and pass M2b self-check

- [ ] **M3 — Retrieval eval** *(Status: Not started | Progress: 0/4)*
  - [ ] Implement Recall@K, Precision@K, MRR, and NDCG@K (`eval/metrics_ir.py`)
  - [ ] Write unit tests with hand-checked metric values
  - [ ] Run evaluation across vector, BM25, and hybrid modes on the 15 RAG cases (Experiment E1)
  - [ ] Record results, update `LEARNING_LOG.md`, and pass M3 self-check

- [ ] **M4 — MCP servers** *(Status: Not started | Progress: 0/4)*
  - [ ] Implement `kb-mcp` Streamable HTTP server (`search_docs`, `doc://{doc_id}`, prompts)
  - [ ] Implement `ops-mcp` STDIO server (`query_logs`, `create_ticket`)
  - [ ] Verify both servers and all primitives with MCP Inspector
  - [ ] Update `LEARNING_LOG.md` and pass M4 self-check

- [ ] **M5 — Single agent and telemetry** *(Status: Not started | Progress: 0/4)*
  - [ ] Implement MCP client discovery (`initialize`, `tools/list`, `resources/list`, `prompts/list`) in `host/mcp_clients.py`
  - [ ] Implement telemetry wrapper (`host/telemetry.py`) writing `results/traces.jsonl` and `results/telemetry.db`
  - [ ] Implement single ReAct agent (`host/single_agent.py`) using discovered MCP tools
  - [ ] Verify end-to-end run + telemetry rows, update `LEARNING_LOG.md`, and pass M5 self-check

- [ ] **M6 — Generation eval** *(Status: Not started | Progress: 0/4)*
  - [ ] Implement deterministic citation checks (`eval/citations.py`)
  - [ ] Implement LLM-as-judge rubrics for retrieval relevance, faithfulness, and citation support (`eval/judge.py`)
  - [ ] Run generation eval over the 15 RAG cases and manually spot-check judge outputs
  - [ ] Update `LEARNING_LOG.md` and pass M6 self-check

- [ ] **M7 — Supervisor mode** *(Status: Not started | Progress: 0/5)*
  - [ ] Build hand-written `langgraph` supervisor + Knowledge and Ops specialist agents (`host/supervisor.py`)
  - [ ] Implement deterministic agent task-completion checks (`eval/task_checks.py`)
  - [ ] Run single vs. hand-built supervisor on the 10 agent tasks (Experiment E3)
  - [ ] Compare hand-built supervisor with `langgraph-supervisor` helper
  - [ ] Update `LEARNING_LOG.md` and pass M7 self-check

- [ ] **M8 — Optimization** *(Status: Not started | Progress: 0/4)*
  - [ ] Apply optimizations one at a time (tool descriptions, chunking tuning / E2, search caching)
  - [ ] Re-run `eval/run_eval.py` with response caching/backoff and build baseline vs. optimized table (Experiment E4)
  - [ ] Generate charts/tables (`eval/report.py`)
  - [ ] Update `LEARNING_LOG.md` and pass M8 self-check

- [ ] **M9 — Write-up** *(Status: Not started | Progress: 0/4)*
  - [ ] Write `README.md` with architecture diagram, setup steps, results tables (E1–E4), and limitations
  - [ ] Decide final optional deliverables (demo GIF/video or blog post)
  - [ ] Finalize `LEARNING_LOG.md`
  - [ ] Verify Definition of Done (Section 15) and pass M9 self-check

## 11. Experiments and expected deliverables

| Experiment | Compares | Primary metrics |
| --- | --- | --- |
| E1 Retrieval method | vector vs BM25 vs hybrid RRF | Recall@K, MRR, NDCG@K |
| E2 Chunking | chunk size and overlap variants | Recall@K, Precision@K |
| E3 Architecture | single agent vs supervisor | task completion, tokens, latency |
| E4 Optimization | baseline vs optimized | tokens, latency, answer quality |

Final deliverables: public repo, architecture diagram, results tables and charts, a limitations section, and a short demo (GIF or video).

## 12. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Free models have flaky tool calling | Keep model names in config, test two or three candidates early, add retry and output validation |
| OpenRouter rate limits stall evals | Backoff, response caching, small batch sizes |
| Corpus too easy, no signal | 40+ docs, near-duplicates, adversarial queries |
| LLM judge is biased or noisy | Different model family as judge, manual spot checks, prefer deterministic checks where possible |
| Small golden set, weak claims | Report it plainly, use wording like "indicative", grow the set if possible |
| Scope creep | Build one section at a time, with no extra domains or UI until the core is done |
| Results not reproducible | Pin models, temperature 0, log versions and dates, keep traces |
| AI-written code the builder does not understand | Build one section at a time, require explanatory comments and self-check questions, and do not move on until the section can be explained |

## 13. Decision log

| Decision | Reason |
| --- | --- |
| MCP as the capability layer, with two servers on different transports | Demonstrates both transports and keeps agents decoupled from tools |
| Single-agent baseline alongside supervisor | The single agent teaches the basic agent loop, the supervisor teaches orchestration, and comparing them shows what multi-agent adds |
| OpenRouter for LLMs, local models for embeddings only | Reliable tool calling without local GPU pain, embeddings stay free |
| Python for this project | Ecosystem fit (MCP SDK, langgraph, eval tooling) |
| Domain-swap extensibility is a design preference, not a deliverable | Not claimed until a second domain is actually demonstrated |
| Learning is the primary goal | Agent orchestration, MCP, LLMs, and RAG are the skills we want, so the supervisor and eval are core, not stretch goals |
| Build the supervisor by hand in langgraph first, then compare with langgraph-supervisor | The prebuilt helper hides the handoff mechanics we want to learn |
| Build in small sections with heavy explanatory comments | The code is written with AI help, so each section must be understood before the next starts |
| Models are ordered lists in config.yaml, one list per role | One entry runs a single model, several entries give a fallback chain, and no code changes are needed to swap models |
| Embeddings: sentence-transformers with bge-small-en-v1.5 | Free, small, runs on CPU in-process, nothing extra to install or run |
| Vector store: ChromaDB behind a small interface | Easiest setup with no server, and the interface keeps it swappable |
| Corpus is mostly LLM-generated and hand-reviewed | No existing docs, and public postmortems are link lists rather than usable text; real public runbooks are optional extras |
| No time schedule; sections are self-contained | The pace is set by understanding each section, not by a calendar |
| Final output form (README only, or also a blog post or video) is decided at M9 | The README is the baseline; anything more is optional and does not affect the build |
| Include incremental ingestion and document versioning as milestone M2b | Core RAG correctness concepts. M2 builds simple ingestion first, then M2b makes it idempotent and incremental, so the reason for each fix is visible |
| Start with 40 synthetic runbooks across 8 services + 4 revised docs in `data/docs_updates/`, skipping external public runbooks for now | Ensures uniform template, aligned seeded logs, and zero license overhead; generator spec list can be expanded anytime |

## 14. Open questions to settle before building

1. Which models go first in the `config.yaml` lists for agents and judge? Decided at M0, after checking what OpenRouter currently offers for free with tool calling.
2. Final corpus size and which public runbooks, if any, we adapt? Decided at M1.

## 15. Definition of done

- All servers and both agent modes run locally from a documented setup.
- `run_eval.py` produces a report card from one command.
- Every section's checkpoint has been passed: you can explain it in your own words without reading the code.
- Results tables for E1 to E4 exist with real measured numbers.
- README includes architecture, setup, results, limitations, and honest notes on what did not work.
- `LEARNING_LOG.md` records what each section taught and what surprised you.
