import logging
import os
from pathlib import Path
from typing import List

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Load .env from app directory
env_path = Path(__file__).parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

DEFAULT_JWT_SECRET = "your-super-secret-key-change-in-production"


class AppSettings(BaseSettings):
    """Application-wide settings"""

    model_config = SettingsConfigDict(
        env_file=str(env_path),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App Info
    app_name: str = Field(default="E-Commerce Agentic AI", description="Application name")
    app_version: str = Field(default="1.0.0", description="Application version")
    app_env: str = Field(default="development", description="Environment (development/production)")
    debug: bool = Field(default=True, description="Debug mode")

    # CORS Settings - for ChatSDK frontend
    cors_origins: List[str] = Field(
        default=["http://localhost:3000", "http://127.0.0.1:3000"],
        description="Allowed CORS origins",
    )
    cors_allow_credentials: bool = True
    cors_allow_methods: List[str] = Field(
        default=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        description="Allowed CORS methods (avoid '*' when credentials are enabled)",
    )
    cors_allow_headers: List[str] = Field(
        default=[
            "Authorization",
            "Content-Type",
            "Accept",
            "Origin",
            "X-Request-ID",
            "X-User-Id",
            "X-User-Email",
        ],
        description="Allowed CORS headers (avoid '*' when credentials are enabled)",
    )

    # JWT Settings
    jwt_secret_key: str = Field(
        default=DEFAULT_JWT_SECRET,
        description="Secret key for JWT (must be overridden in production)",
    )
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 24

    # Runtime limits
    request_timeout_seconds: int = Field(
        default=120,
        ge=5,
        description="Hard timeout for a full agent run (seconds)",
    )
    usd_to_vnd_rate: float = Field(
        default=26000.0,
        gt=0,
        description="Single source of truth for USD -> VND conversion",
    )

    # Chat / auth throttling (uses Redis when REDIS_URL is configured; falls back to in-process)
    redis_url: str = Field(
        default="",
        description="Optional Redis connection URL (e.g. redis://redis:6379/0) for distributed rate limiting",
    )
    rate_limit_chat_per_minute: int = Field(default=20, ge=1)
    rate_limit_auth_per_minute: int = Field(default=10, ge=1)

    # Scoring & report engine
    scoring_max_products: int = Field(default=8, ge=1, le=30)
    buyer_report_max_products: int = Field(default=6, ge=1, le=20)
    scoring_cache_ttl_seconds: int = Field(default=600, ge=0)

    # Phase 2 AI Engine features
    enable_hybrid_search: bool = Field(
        default=True,
        description="Enable pgvector + lexical hybrid search with RRF when available",
    )
    min_search_results_before_relax: int = Field(
        default=3,
        ge=1,
        le=15,
        description="Trigger automatic query relaxation if fewer products are found",
    )
    use_optimized_prompts: bool = Field(
        default=False,
        description="Load APO-optimized buyer prompt templates from app/data/optimized_prompts",
    )

    @model_validator(mode="after")
    def _validate_security(self) -> "AppSettings":
        weak_secret = (
            not self.jwt_secret_key
            or self.jwt_secret_key == DEFAULT_JWT_SECRET
            or len(self.jwt_secret_key) < 32
        )
        if weak_secret:
            if self.app_env.lower() == "production":
                raise ValueError(
                    "JWT_SECRET_KEY must be set to a strong value (>= 32 chars) "
                    "when APP_ENV=production"
                )
            logging.getLogger(__name__).warning(
                "JWT_SECRET_KEY is weak/default. This is only acceptable in local "
                "development; set a strong secret before deploying."
            )
        if "*" in self.cors_allow_methods or "*" in self.cors_allow_headers:
            logging.getLogger(__name__).warning(
                "CORS methods/headers are set to '*'. Prefer an explicit allowlist "
                "when credentials are enabled."
            )
        return self


class LLMConfig(BaseSettings):
    """Cấu hình cho LLM (hỗ trợ Google AI Studio Gemini và OpenAI-compatible)."""

    model_config = SettingsConfigDict(
        env_file=str(env_path),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Provider selection: "google" or "openai"
    llm_provider: str = Field(
        default="openai",
        description="LLM provider ('google' for Google AI Studio Gemini, 'openai' for OpenAI-compatible)",
    )

    # Google AI Studio (Gemini) Configuration
    google_api_key: str = Field(default="", description="Google AI Studio API Key")
    google_model: str = Field(
        default="gemini-3.1-flash-lite",
        description="Primary Google Gemini model name",
    )
    google_fallback_model: str = Field(
        default="gemini-3-flash-preview",
        description="Fallback Google Gemini model used automatically on 503/429 spikes",
    )
    google_embedding_model: str = Field(
        default="models/gemini-embedding-001",
        description="Google embedding model for pgvector hybrid search",
    )
    llm_timeout_seconds: int = Field(
        default=30,
        ge=5,
        description="Per-call HTTP timeout for LLM requests (seconds)",
    )
    llm_max_retries: int = Field(
        default=1,
        ge=0,
        le=6,
        description="Max retry attempts on transient LLM errors (keep low to fail over quickly)",
    )

    # OpenAI / OpenAI-compatible Configuration
    openai_api_key: str = Field(default="", description="OpenAI API Key")
    openai_base_url: str | None = Field(
        default=None,
        description="Optional base URL for OpenAI-compatible providers (OpenRouter, Groq, Ollama, etc.)",
    )
    openai_model: str = Field(default="gpt-4o-mini", description="OpenAI model name")
    openai_embedding_model: str = Field(
        default="text-embedding-3-small",
        description="OpenAI embedding model for pgvector hybrid search",
    )
    openai_temperature: float = Field(
        default=0.4, description="Temperature for LLM responses"
    )
    openai_max_tokens: int | None = Field(
        default=None, description="Maximum tokens for LLM responses"
    )


def extract_text_content(content: object) -> str:
    """Normalize AIMessage / AIMessageChunk content (str or list of text blocks) to plain str."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                text = block.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)
    return str(content) if content is not None else ""


def create_llm(cfg: LLMConfig, model_override: str | None = None):
    """Instantiate the configured chat model (Google Gemini or OpenAI)."""
    provider = (cfg.llm_provider or "openai").strip().lower()
    if provider == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI

        google_key = cfg.google_api_key or os.getenv("GOOGLE_API_KEY") or ""
        kwargs = {
            "model": model_override or cfg.google_model,
            "temperature": cfg.openai_temperature,
            "google_api_key": google_key,
            "max_retries": cfg.llm_max_retries,
            "timeout": cfg.llm_timeout_seconds,
        }
        if cfg.openai_max_tokens is not None:
            kwargs["max_output_tokens"] = cfg.openai_max_tokens
        return ChatGoogleGenerativeAI(**kwargs)

    api_key = cfg.openai_api_key or os.getenv("OPENAI_API_KEY") or ""
    kwargs = {
        "model": model_override or cfg.openai_model,
        "temperature": cfg.openai_temperature,
        "max_tokens": cfg.openai_max_tokens,
        "api_key": api_key,
    }
    if cfg.openai_base_url:
        kwargs["base_url"] = cfg.openai_base_url
    return ChatOpenAI(**kwargs)


def create_fallback_llm(cfg: LLMConfig):
    """Create a secondary model for automatic failover on 503/429 spikes."""
    provider = (cfg.llm_provider or "openai").strip().lower()
    if provider == "google" and cfg.google_fallback_model and cfg.google_fallback_model != cfg.google_model:
        return create_llm(cfg, model_override=cfg.google_fallback_model)
    return None


def invoke_structured_with_fallback(schema, prompt_or_template, payload: dict | None = None):
    """Run ``with_structured_output(schema)`` on primary ``llm`` and fail over to ``fallback_llm``."""
    from loguru import logger

    candidates = [llm] + ([fallback_llm] if fallback_llm is not None else [])
    last_exc: Exception | None = None
    for idx, model in enumerate(candidates):
        try:
            structured = model.with_structured_output(schema)
            if payload is not None:
                return (prompt_or_template | structured).invoke(payload)
            return structured.invoke(prompt_or_template)
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if idx + 1 < len(candidates):
                logger.warning("Primary LLM failed ({}), failing over to fallback model", type(exc).__name__)
    assert last_exc is not None
    raise last_exc


def invoke_chat_with_fallback(prompt_template, payload: dict, tags: list[str] | None = None):
    """Invoke a ChatPromptTemplate | llm chain with automatic fallback on transient errors."""
    from loguru import logger

    candidates = [llm] + ([fallback_llm] if fallback_llm is not None else [])
    last_exc: Exception | None = None
    for idx, model in enumerate(candidates):
        try:
            runnable = model.with_config(tags=tags) if tags else model
            return (prompt_template | runnable).invoke(payload)
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if idx + 1 < len(candidates):
                logger.warning("Primary chat LLM failed ({}), failing over to fallback model", type(exc).__name__)
    assert last_exc is not None
    raise last_exc


# Initialize settings
settings = AppSettings()
llm_settings = LLMConfig()

# Create LLM instances based on LLM_PROVIDER
llm = create_llm(llm_settings)
fallback_llm = create_fallback_llm(llm_settings)
