# scripts/m0_check_llm.py: M0 checkpoint script #1.
# Loads and validates config.yaml, reads OPENROUTER_API_KEY from environment/.env,
# sends one basic prompt through OpenRouterClient, and prints which model answered.
# Run with: uv run python scripts/m0_check_llm.py

from __future__ import annotations

import sys
from pathlib import Path

# Why: Running `python scripts/m0_check_llm.py` puts `scripts/` on sys.path[0]
# rather than the repo root; adding the parent ensures `host` imports cleanly
# without requiring an editable package install yet.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from host.config import get_api_key, load_config
from host.llm_client import OpenRouterClient


def main() -> None:
    """Validate config/API key and run a single non-tool chat prompt."""
    config = load_config()
    # Explicitly verify key resolution up front so missing-key errors are clear.
    _ = get_api_key(config)

    client = OpenRouterClient(config)
    response = client.complete(
        role="agent",
        messages=[
            {
                "role": "user",
                "content": "Reply with one short sentence confirming you are online.",
            }
        ],
    )

    print("Config valid: OK")
    print(f"Requested model: {response.requested_model}")
    print(f"Actual model:    {response.actual_model}")
    print(f"Attempts:        {response.attempts}")
    print(f"Tokens (in/out): {response.input_tokens} / {response.output_tokens}")
    print(f"Latency (ms):    {response.latency_ms:.1f}")
    print(f"Reply:           {response.content}")


if __name__ == "__main__":
    main()
