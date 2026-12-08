# host/config.py: Loads and validates `config.yaml` using Pydantic models, and
# resolves secrets from `.env` / environment variables.
# Fits in the system as the single source of truth imported by scripts, agents,
# retrieval modules, and the eval harness.

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, model_validator


class ModelChainsConfig(BaseModel):
    """Ordered model fallback lists per role.

    Why: Keeping separate lists per role lets us pair a fast tool-calling model
    for the agent with an independent model family for the LLM judge without
    changing any Python code.
    """

    agent: list[str] = Field(min_length=1)
    judge: list[str] = Field(min_length=1)
    generator: list[str] = Field(min_length=1)


class LLMConfig(BaseModel):
    """Settings for OpenRouter API access and retry/fallback behavior."""

    provider: Literal["openrouter"] = "openrouter"
    base_url: str
    api_key_env: str = Field(min_length=1)
    models: ModelChainsConfig
    temperature: float = Field(ge=0.0, le=2.0)
    max_retries: int = Field(ge=1, le=10)
    timeout_seconds: int = Field(ge=5, le=300)


class EmbeddingsConfig(BaseModel):
    """Local embedding model settings (used from M2 onward)."""

    model: str = Field(min_length=1)
    device: str = Field(min_length=1)


class RetrievalConfig(BaseModel):
    """Chunking, search mode, and RRF settings (used from M2 onward)."""

    mode: Literal["vector", "bm25", "hybrid"]
    top_k: int = Field(ge=1, le=50)
    chunk_size: int = Field(ge=50, le=10000)
    chunk_overlap: int = Field(ge=0, le=5000)
    rrf_k: int = Field(ge=1, le=1000)

    @model_validator(mode="after")
    def validate_overlap_smaller_than_chunk(self) -> RetrievalConfig:
        """Ensure chunk_overlap < chunk_size so sliding windows always advance."""
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError(
                f"chunk_overlap ({self.chunk_overlap}) must be smaller than "
                f"chunk_size ({self.chunk_size})"
            )
        return self


class IngestionConfig(BaseModel):
    """Document hashing and version filtering settings (used from M2b onward)."""

    hash_algorithm: Literal["sha256"] = "sha256"
    search_active_only: bool = True


class AgentConfig(BaseModel):
    """Agent host execution mode and step budget (used from M5 onward)."""

    mode: Literal["single", "supervisor"]
    max_steps: int = Field(ge=1, le=50)


class KBServerConfig(BaseModel):
    """Network bind settings for the kb-mcp Streamable HTTP server (M4 onward)."""

    host: str = Field(min_length=1)
    port: int = Field(ge=1, le=65535)


class PathsConfig(BaseModel):
    """Workspace-relative file and directory locations for data and outputs."""

    docs_dir: Path
    ops_db: Path
    vector_store_dir: Path
    eval_dataset: Path
    telemetry_db: Path
    traces: Path


class AppConfig(BaseModel):
    """Top-level validated configuration matching config.yaml."""

    llm: LLMConfig
    embeddings: EmbeddingsConfig
    retrieval: RetrievalConfig
    ingestion: IngestionConfig
    agent: AgentConfig
    kb_server: KBServerConfig
    paths: PathsConfig


# Default to config.yaml at the repository root regardless of current working directory.
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.yaml"


def load_config(config_path: Path | str = DEFAULT_CONFIG_PATH) -> AppConfig:
    """Load and validate config.yaml into an AppConfig object.

    Inputs:
        config_path: Path to the YAML configuration file.
    Outputs:
        Validated AppConfig instance.
    Why: Validating with Pydantic at startup turns silent config typos (like a
    misspelled retrieval mode) into immediate, readable errors.
    """
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        raw_data = yaml.safe_load(f) or {}

    return AppConfig.model_validate(raw_data)


def get_api_key(config: AppConfig, env_file: Path | str | None = None) -> str:
    """Load the OpenRouter API key from `.env` and process environment variables.

    Inputs:
        config: Validated AppConfig naming the env var in `config.llm.api_key_env`.
        env_file: Optional path to a `.env` file (defaults to repo-root `.env`).
    Outputs:
        Non-empty API key string.
    Why: Loading `.env` here lets local scripts work without manual shell exports,
    while keeping `override=False` so real environment variables take precedence.
    """
    dotenv_path = Path(env_file) if env_file else DEFAULT_CONFIG_PATH.parent / ".env"
    if dotenv_path.exists():
        load_dotenv(dotenv_path=dotenv_path, override=False)

    env_var = config.llm.api_key_env
    api_key = os.getenv(env_var, "").strip()
    if not api_key:
        raise RuntimeError(
            f"Missing API key: environment variable '{env_var}' is unset or empty. "
            "Copy .env.example to .env and add your OpenRouter API key."
        )
    return api_key
