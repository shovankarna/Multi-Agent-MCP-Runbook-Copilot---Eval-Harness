# scripts/m1_generate_corpus.py: Generates the synthetic Markdown runbooks in
# `data/docs/` (40 v1 docs) and `data/docs_updates/` (4 v2 docs) using OpenRouter.
# Fits in the system as the M1 data-generation entrypoint; downstream M2/M2b
# ingestion reads the files produced here.
# Run with: uv run python scripts/m1_generate_corpus.py

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from host.config import get_api_key, load_config
from host.llm_client import OpenRouterClient
from scripts.m1_corpus_specs import BASELINE_SPECS, UPDATE_SPECS, RunbookSpec

REQUIRED_HEADINGS = ("## Symptoms", "## Diagnosis", "## Resolution", "## Escalation")

SYSTEM_PROMPT = """You are a senior site reliability engineer writing concise, realistic
internal incident runbooks. Follow these rules strictly:
1. Output ONLY the Markdown body containing these exact four H2 sections in order:
   ## Symptoms
   ## Diagnosis
   ## Resolution
   ## Escalation
2. Do NOT output YAML front matter (no `---` block) and do NOT add an H1 title.
3. Do NOT wrap the entire output in triple-backtick markdown fences.
4. Keep each runbook focused, operational, and ~220-350 words with realistic commands,
   thresholds, and the exact log error markers provided in the prompt.
5. Mention the service name and exact failure mode clearly so near-duplicate runbooks
   remain distinguishable upon careful reading."""


def _strip_outer_code_fence(text: str) -> str:
    """Remove accidental outer ```markdown ... ``` wrappers if an LLM emits them."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\s*\n", "", cleaned)
        cleaned = re.sub(r"\n```\s*$", "", cleaned)
    # Also strip accidental leading YAML front matter if the model ignored rule 2.
    if cleaned.startswith("---\n"):
        parts = cleaned.split("\n---\n", 1)
        if len(parts) == 2:
            cleaned = parts[1]
    return cleaned.strip()


def _has_required_headings(body: str) -> bool:
    """Verify all four required H2 headings appear in order in the generated body."""
    positions = [body.find(h) for h in REQUIRED_HEADINGS]
    return all(pos != -1 for pos in positions) and positions == sorted(positions)


def format_front_matter(spec: RunbookSpec) -> str:
    """Render deterministic YAML front matter matching Section 9.2 of the project plan.

    Why: Generating front matter in Python rather than letting the LLM write it
    guarantees `doc_id`, `version`, `severity`, and `status` never drift from specs.
    """
    return (
        "---\n"
        f"doc_id: {spec.doc_id}\n"
        f"service: {spec.service}\n"
        f"title: {spec.title}\n"
        f"severity: {spec.severity}\n"
        f"version: {spec.version}\n"
        f"status: {spec.status}\n"
        f"last_reviewed: {spec.last_reviewed}\n"
        "---\n\n"
    )


def build_user_prompt(spec: RunbookSpec) -> str:
    """Construct the scenario prompt for a single RunbookSpec."""
    markers = ", ".join(spec.log_markers)
    return (
        f"Write the runbook body for:\n"
        f"- doc_id: {spec.doc_id}\n"
        f"- service: {spec.service}\n"
        f"- title: {spec.title}\n"
        f"- severity: {spec.severity}\n"
        f"- version: {spec.version}\n"
        f"- last_reviewed: {spec.last_reviewed}\n"
        f"- scenario details: {spec.scenario_notes}\n"
        f"- required log/error markers to reference: {markers}\n"
    )


def generate_one(client: OpenRouterClient, spec: RunbookSpec, max_format_retries: int = 2) -> str:
    """Generate and validate a single runbook Markdown document with front matter."""
    user_prompt = build_user_prompt(spec)
    last_body = ""
    for attempt in range(1, max_format_retries + 2):
        resp = client.complete(
            role="generator",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
        )
        body = _strip_outer_code_fence(resp.content or "")
        last_body = body
        if _has_required_headings(body) and len(body) >= 200:
            print(
                f"  generated {spec.doc_id} (v{spec.version}) "
                f"via {resp.actual_model} in {resp.latency_ms:.0f}ms"
            )
            return format_front_matter(spec) + body + "\n"
        print(
            f"  retry {attempt} for {spec.doc_id}: missing required headings or too short",
            file=sys.stderr,
        )

    raise RuntimeError(
        f"Failed to generate valid runbook body for '{spec.doc_id}'. Last output:\n{last_body[:300]}"
    )


def generate_batch(
    client: OpenRouterClient,
    specs: list[RunbookSpec],
    out_dir: Path,
    force: bool = False,
    delay_seconds: float = 0.5,
) -> tuple[int, int]:
    """Generate missing runbooks in `specs` into `out_dir`, returning (created, skipped)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    created = 0
    skipped = 0

    for spec in specs:
        target = out_dir / f"{spec.doc_id}.md"
        if target.exists() and not force:
            skipped += 1
            continue

        content = generate_one(client, spec)
        target.write_text(content, encoding="utf-8")
        created += 1
        if delay_seconds > 0:
            time.sleep(delay_seconds)

    return created, skipped


def main() -> int:
    """CLI entrypoint to generate baseline runbooks and v2 updates."""
    parser = argparse.ArgumentParser(description="Generate synthetic runbooks for M1.")
    parser.add_argument("--force", action="store_true", help="Regenerate existing files.")
    parser.add_argument("--delay", type=float, default=0.5, help="Delay between API calls (s).")
    parser.add_argument("--limit", type=int, default=0, help="Optional max baseline docs to create.")
    args = parser.parse_args()

    config = load_config()
    _ = get_api_key(config)
    client = OpenRouterClient(config)

    docs_dir = Path(config.paths.docs_dir)
    updates_dir = docs_dir.parent / "docs_updates"

    baseline = BASELINE_SPECS[: args.limit] if args.limit > 0 else BASELINE_SPECS
    print(f"Generating baseline runbooks into {docs_dir} ({len(baseline)} specs)...")
    c_base, s_base = generate_batch(client, baseline, docs_dir, force=args.force, delay_seconds=args.delay)

    updates = [] if args.limit > 0 else UPDATE_SPECS
    c_upd, s_upd = (0, 0)
    if updates:
        print(f"Generating v2 update runbooks into {updates_dir} ({len(updates)} specs)...")
        c_upd, s_upd = generate_batch(client, updates, updates_dir, force=args.force, delay_seconds=args.delay)

    print(
        f"Done. Baseline: {c_base} created, {s_base} skipped. "
        f"Updates: {c_upd} created, {s_upd} skipped."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
