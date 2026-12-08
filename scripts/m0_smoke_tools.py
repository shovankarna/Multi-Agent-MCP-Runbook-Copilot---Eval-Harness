# scripts/m0_smoke_tools.py: M0 checkpoint script #2.
# Tests tool calling individually against every model configured under `llm.models.agent`
# in config.yaml so we know up front which free models reliably emit valid tool JSON.
# Run with: uv run python scripts/m0_smoke_tools.py

from __future__ import annotations

import sys
from pathlib import Path

# Why: Ensure the repo root is on sys.path when executed directly as a script.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from host.config import get_api_key, load_config
from host.llm_client import OpenRouterClient

# Minimal OpenAI-format tool schema mimicking our future `search_docs` tool.
SMOKE_TOOL = [
    {
        "type": "function",
        "function": {
            "name": "lookup_runbook",
            "description": "Look up an incident runbook for a given service name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "service": {
                        "type": "string",
                        "description": "Service name, e.g. payments or auth.",
                    }
                },
                "required": ["service"],
            },
        },
    }
]


def main() -> int:
    """Run a tool-calling smoke test for each configured agent model.

    Outputs:
        Exit code 0 if at least one configured agent model succeeded, 1 if all failed.
    """
    config = load_config()
    _ = get_api_key(config)
    client = OpenRouterClient(config)

    messages = [
        {
            "role": "system",
            "content": "You must call the lookup_runbook tool to answer service questions.",
        },
        {
            "role": "user",
            "content": "Look up the runbook for the payments service.",
        },
    ]

    passed = 0
    for model_id in config.llm.models.agent:
        print(f"\n--- Testing agent model: {model_id} ---")
        try:
            # Override the fallback chain so we test each candidate model in isolation.
            resp = client.complete(
                role="agent",
                messages=messages,
                tools=SMOKE_TOOL,
                tool_choice="auto",
                model_override=model_id,
            )
            if not resp.tool_calls:
                print(
                    f"FAIL | actual={resp.actual_model} | "
                    f"Model replied with text instead of a tool call: {resp.content!r}"
                )
                continue

            call = resp.tool_calls[0]
            print(
                f"PASS | actual={resp.actual_model} | "
                f"tool={call.name} | args={call.arguments} | "
                f"latency={resp.latency_ms:.1f}ms | "
                f"tokens={resp.input_tokens}/{resp.output_tokens}"
            )
            passed += 1
        except Exception as exc:  # noqa: BLE001 - report per-model failure cleanly
            print(f"FAIL | error={exc}")

    total = len(config.llm.models.agent)
    print(f"\nSummary: {passed}/{total} configured agent models passed tool-calling smoke test.")
    return 0 if passed > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
