# host/llm_client.py: OpenRouter chat-completions client with ordered model fallback,
# exponential-backoff retries, and malformed tool-call detection.
# Fits in the system as the shared LLM wrapper called by M0 smoke tests, M1 corpus
# generation, M6 LLM-as-judge, and agent calls.

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Literal

from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    InternalServerError,
    OpenAI,
    RateLimitError,
)

from host.config import AppConfig, get_api_key

RoleName = Literal["agent", "judge", "generator"]

# Transient OpenAI-SDK errors worth retrying on the *same* model before falling back.
RETRYABLE_ERRORS = (
    RateLimitError,
    APITimeoutError,
    APIConnectionError,
    InternalServerError,
)


class MalformedToolCallError(ValueError):
    """Raised when a model emits a tool call whose JSON arguments fail to parse."""


@dataclass
class ParsedToolCall:
    """Normalized representation of a single LLM tool invocation."""

    id: str
    name: str
    arguments: dict[str, Any]
    raw_arguments: str


@dataclass
class LLMResponse:
    """Structured result returned by OpenRouterClient.complete().

    Why: Returning both `requested_model` and `actual_model` makes fallback chains
    and routers like `openrouter/free` transparent for reproducibility logs.
    """

    content: str | None
    tool_calls: list[ParsedToolCall]
    requested_model: str
    actual_model: str
    attempts: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0


def parse_tool_calls(raw_tool_calls: Any) -> list[ParsedToolCall]:
    """Validate and parse tool calls returned by the OpenAI chat-completions API.

    Inputs:
        raw_tool_calls: `message.tool_calls` sequence from the SDK response (or None).
    Outputs:
        List of ParsedToolCall objects with decoded dict arguments.
    Why: Free-tier models occasionally emit truncated or non-JSON tool arguments
    (e.g. trailing commas or plain text). Raising MalformedToolCallError lets the
    fallback loop recover by trying the next model in the chain.
    """
    if not raw_tool_calls:
        return []

    parsed: list[ParsedToolCall] = []
    for tc in raw_tool_calls:
        raw_args = tc.function.arguments or "{}"
        try:
            decoded = json.loads(raw_args)
        except json.JSONDecodeError as exc:
            raise MalformedToolCallError(
                f"Tool '{tc.function.name}' returned invalid JSON arguments: {raw_args!r}"
            ) from exc

        if not isinstance(decoded, dict):
            raise MalformedToolCallError(
                f"Tool '{tc.function.name}' arguments must be a JSON object, got {type(decoded).__name__}"
            )

        parsed.append(
            ParsedToolCall(
                id=tc.id,
                name=tc.function.name,
                arguments=decoded,
                raw_arguments=raw_args,
            )
        )
    return parsed


class OpenRouterClient:
    """Thin OpenAI-SDK wrapper over OpenRouter with per-role fallback chains.

    Why: We chose the official `openai` SDK pointed at OpenRouter's `base_url`
    instead of raw `httpx` requests so message and `tools` schemas match the
    standard OpenAI contract used throughout LangGraph and MCP adapters later.
    """

    def __init__(
        self,
        config: AppConfig,
        api_key: str | None = None,
        client: OpenAI | None = None,
    ) -> None:
        """Initialize the OpenRouter client from validated AppConfig.

        Inputs:
            config: Validated AppConfig containing base_url, models, retries, timeout.
            api_key: Optional explicit API key (defaults to reading from env/`.env`).
            client: Optional pre-built OpenAI client (used in unit tests to mock API calls).
        """
        self.config = config
        if client is not None:
            self._client = client
        else:
            resolved_key = api_key or get_api_key(config)
            self._client = OpenAI(
                base_url=config.llm.base_url,
                api_key=resolved_key,
                timeout=config.llm.timeout_seconds,
            )

    def complete(
        self,
        role: RoleName,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        temperature: float | None = None,
        model_override: str | None = None,
    ) -> LLMResponse:
        """Send a chat completion using the role's configured fallback model list.

        Inputs:
            role: Which model chain in `config.llm.models` to use ("agent", "judge", "generator").
            messages: OpenAI-format list of role/content message dicts.
            tools: Optional OpenAI-format list of tool schemas.
            tool_choice: Optional tool selection hint (e.g., "auto" or "required").
            temperature: Optional override; defaults to `config.llm.temperature`.
            model_override: If set, test only that single model instead of the full chain.
        Outputs:
            LLMResponse with text, parsed tool calls, model attribution, and usage stats.
        """
        candidates = [model_override] if model_override else getattr(self.config.llm.models, role)
        temp = self.config.llm.temperature if temperature is None else temperature

        attempts: list[str] = []
        last_error: Exception | None = None

        for model_id in candidates:
            # Retry transient failures on the current model before advancing to the next.
            for retry_idx in range(self.config.llm.max_retries):
                attempts.append(model_id)
                t0 = time.perf_counter()
                try:
                    kwargs: dict[str, Any] = {
                        "model": model_id,
                        "messages": messages,
                        "temperature": temp,
                    }
                    if tools:
                        kwargs["tools"] = tools
                    if tool_choice is not None:
                        kwargs["tool_choice"] = tool_choice

                    raw = self._client.chat.completions.create(**kwargs)
                    latency_ms = (time.perf_counter() - t0) * 1000.0

                    if not raw.choices:
                        raise MalformedToolCallError(f"Model '{model_id}' returned empty choices.")

                    msg = raw.choices[0].message
                    parsed_calls = parse_tool_calls(getattr(msg, "tool_calls", None))
                    usage = getattr(raw, "usage", None)

                    return LLMResponse(
                        content=msg.content,
                        tool_calls=parsed_calls,
                        requested_model=model_id,
                        actual_model=getattr(raw, "model", None) or model_id,
                        attempts=attempts,
                        input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                        output_tokens=getattr(usage, "completion_tokens", 0) or 0,
                        latency_ms=latency_ms,
                    )
                except RETRYABLE_ERRORS as exc:
                    last_error = exc
                    # Exponential backoff (1s, 2s, 4s...) only if another retry remains.
                    if retry_idx + 1 < self.config.llm.max_retries:
                        time.sleep(2**retry_idx)
                    continue
                except (MalformedToolCallError, APIError) as exc:
                    # Non-retryable model error (e.g., 404 model unavailable, 400 unsupported
                    # tool schema, or malformed tool-call JSON): move straight to next fallback.
                    last_error = exc
                    break

        raise RuntimeError(
            f"All models failed for role '{role}' (tried {attempts}). Last error: {last_error}"
        ) from last_error
