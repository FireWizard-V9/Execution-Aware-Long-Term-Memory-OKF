"""Application settings, read once from the environment."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from execution_memory.constants import PROVIDER_AUTO, PROVIDER_DATABRICKS, PROVIDER_OPENROUTER

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class LlmSettings:
    """The chat model every agent uses; api_key and base_url apply to OpenRouter only."""

    provider: str
    model: str
    max_tokens: int
    timeout_seconds: int
    base_url: str = ""
    api_key: str = field(default="", repr=False)

    @property
    def label(self) -> str:
        return f"{self.model} ({self.provider})"


@dataclass(frozen=True)
class Settings:
    llm: LlmSettings
    databricks_configured: bool
    genie_wait_seconds: int
    genie_space_id: str
    genie_verifier_space_id: str
    genie_max_rows: int
    bundle_dir: Path
    sandbox_db: Path
    output_dir: Path
    runs_dir: Path
    conversations_dir: Path
    tenant: str
    agent_role: str
    agent_version: str
    sample_order_rows: int
    sample_product_rows: int
    sample_seed: int
    insert_timeout_rows: int
    business_utc_offset_hours: int
    dashboard_budget_seconds: float
    strategy_min_episodes: int
    stale_after_days: int
    recall_limit: int
    max_agent_steps: int
    tool_result_rows: int
    chat_max_agent_calls: int
    chat_history_turns: int
    app_host: str
    app_port: int
    allowed_hosts: tuple[str, ...]
    log_level: str


@dataclass(frozen=True)
class DataSettings:
    """Where the Genie setup script writes the sample tables."""

    catalog: str
    schema: str
    warehouse_id: str
    sample_order_rows: int
    sample_seed: int
    business_utc_offset_hours: int
    log_level: str


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(f"{name} is not set; copy .env.example to .env and fill it in")
    return value


def _positive(name: str) -> int:
    value = int(_required(name))
    if value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _path(name: str) -> Path:
    path = Path(_required(name))
    return path if path.is_absolute() else _PROJECT_ROOT / path


def _identifier(name: str) -> str:
    # Used in SQL and folder names, so only plain identifiers are accepted.
    value = _required(name)
    if not value.replace("-", "_").isidentifier():
        raise ValueError(f"{name} must be a plain identifier")
    return value


def _databricks_configured() -> bool:
    return any(os.getenv(name, "").strip() for name in ("DATABRICKS_CONFIG_PROFILE", "DATABRICKS_HOST"))


def _provider() -> str:
    # auto picks Databricks when a profile or host is set, otherwise OpenRouter when its key is set.
    provider = os.getenv("LLM_PROVIDER", PROVIDER_AUTO).strip().lower() or PROVIDER_AUTO
    if provider == PROVIDER_AUTO:
        if _databricks_configured():
            return PROVIDER_DATABRICKS
        if os.getenv("OPENROUTER_API_KEY", "").strip():
            return PROVIDER_OPENROUTER
        raise ValueError("No LLM is configured: set DATABRICKS_CONFIG_PROFILE or OPENROUTER_API_KEY in .env")
    if provider not in (PROVIDER_DATABRICKS, PROVIDER_OPENROUTER):
        raise ValueError(f"LLM_PROVIDER must be auto, {PROVIDER_DATABRICKS} or {PROVIDER_OPENROUTER}")
    return provider


def load_llm_settings() -> LlmSettings:
    provider = _provider()
    max_tokens, timeout = _positive("LLM_MAX_TOKENS"), _positive("LLM_TIMEOUT_SECONDS")
    if provider == PROVIDER_OPENROUTER:
        return LlmSettings(
            provider=provider,
            model=_required("OPENROUTER_MODEL"),
            max_tokens=max_tokens,
            timeout_seconds=timeout,
            base_url=_required("OPENROUTER_BASE_URL"),
            api_key=_required("OPENROUTER_API_KEY"),
        )
    return LlmSettings(provider, _required("CHAT_MODEL"), max_tokens, timeout)


def _load_env() -> None:
    load_dotenv(_PROJECT_ROOT / ".env")


def load_settings() -> Settings:
    """Load .env (real environment variables win) and validate every setting."""
    _load_env()
    return Settings(
        llm=load_llm_settings(),
        databricks_configured=_databricks_configured(),
        genie_wait_seconds=_positive("GENIE_WAIT_SECONDS"),
        genie_space_id=os.getenv("GENIE_SPACE_ID", "").strip(),
        genie_verifier_space_id=os.getenv("GENIE_VERIFIER_SPACE_ID", "").strip(),
        genie_max_rows=_positive("GENIE_MAX_ROWS"),
        bundle_dir=_path("BUNDLE_DIR"),
        sandbox_db=_path("SANDBOX_DB"),
        output_dir=_path("OUTPUT_DIR"),
        runs_dir=_path("RUNS_DIR"),
        conversations_dir=_path("CONVERSATIONS_DIR"),
        tenant=_identifier("TENANT"),
        agent_role=_identifier("AGENT_ROLE"),
        agent_version=_required("AGENT_VERSION"),
        sample_order_rows=_positive("SAMPLE_ORDER_ROWS"),
        sample_product_rows=_positive("SAMPLE_PRODUCT_ROWS"),
        sample_seed=int(_required("SAMPLE_SEED")),
        insert_timeout_rows=_positive("INSERT_TIMEOUT_ROWS"),
        business_utc_offset_hours=int(_required("BUSINESS_UTC_OFFSET_HOURS")),
        dashboard_budget_seconds=float(_required("DASHBOARD_BUDGET_SECONDS")),
        strategy_min_episodes=_positive("STRATEGY_MIN_EPISODES"),
        stale_after_days=_positive("STALE_AFTER_DAYS"),
        recall_limit=_positive("RECALL_LIMIT"),
        max_agent_steps=_positive("MAX_AGENT_STEPS"),
        tool_result_rows=_positive("TOOL_RESULT_ROWS"),
        chat_max_agent_calls=_positive("CHAT_MAX_AGENT_CALLS"),
        chat_history_turns=_positive("CHAT_HISTORY_TURNS"),
        app_host=_required("APP_HOST"),
        app_port=_positive("APP_PORT"),
        allowed_hosts=tuple(h.strip() for h in _required("ALLOWED_HOSTS").split(",") if h.strip()),
        log_level=_required("LOG_LEVEL").upper(),
    )


def load_data_settings() -> DataSettings:
    _load_env()
    return DataSettings(
        catalog=_identifier("DATA_CATALOG"),
        schema=_identifier("DATA_SCHEMA"),
        warehouse_id=_required("SQL_WAREHOUSE_ID"),
        sample_order_rows=_positive("SAMPLE_ORDER_ROWS"),
        sample_seed=int(_required("SAMPLE_SEED")),
        business_utc_offset_hours=int(_required("BUSINESS_UTC_OFFSET_HOURS")),
        log_level=_required("LOG_LEVEL").upper(),
    )
