from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from execution_memory.config import LlmSettings, load_llm_settings
from execution_memory.integrations.genie_space import GenieSpaceClient
from execution_memory.llm.providers import build_chat_model

SPACE = "0" * 32


def _env(monkeypatch: pytest.MonkeyPatch, **values: str) -> None:
    for name in ("LLM_PROVIDER", "DATABRICKS_CONFIG_PROFILE", "DATABRICKS_HOST", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    base = {"LLM_MAX_TOKENS": "100", "LLM_TIMEOUT_SECONDS": "5", "CHAT_MODEL": "endpoint-x"}
    base |= {"OPENROUTER_MODEL": "openai/gpt-4o-mini", "OPENROUTER_BASE_URL": "https://openrouter.ai/api/v1"}
    for name, value in (base | values).items():
        monkeypatch.setenv(name, value)


def test_auto_prefers_databricks_when_profile_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    _env(monkeypatch, DATABRICKS_CONFIG_PROFILE="dev", OPENROUTER_API_KEY="k")
    llm = load_llm_settings()
    assert (llm.provider, llm.model) == ("databricks", "endpoint-x")


def test_auto_falls_back_to_openrouter(monkeypatch: pytest.MonkeyPatch) -> None:
    _env(monkeypatch, OPENROUTER_API_KEY="secret-key")
    llm = load_llm_settings()
    assert (llm.provider, llm.model) == ("openrouter", "openai/gpt-4o-mini")
    assert "secret-key" not in repr(llm)


def test_no_provider_configured_fails_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    _env(monkeypatch)
    with pytest.raises(ValueError, match="No LLM is configured"):
        load_llm_settings()


def test_openrouter_model_needs_no_databricks() -> None:
    llm = LlmSettings("openrouter", "openai/gpt-4o-mini", 100, 5, "https://openrouter.ai/api/v1", "k")

    def no_workspace() -> Any:
        raise AssertionError("Databricks must not be touched for OpenRouter")

    model = build_chat_model(llm, no_workspace)
    assert model.model_name == "openai/gpt-4o-mini"


class _FakeGenieApi:
    def start_conversation_and_wait(self, space_id: str, question: str, timeout: Any) -> Any:
        body = {"id": "m1", "conversation_id": "c1", "status": "COMPLETED", "attachments": []}
        return SimpleNamespace(as_dict=lambda: body)

    def get_message_attachment_query_result(self, *_ids: str) -> Any:
        body = {
            "statement_response": {
                "manifest": {"schema": {"columns": [{"name": "dept"}]}, "total_row_count": 1},
                "result": {"data_array": [["Sales"]]},
            }
        }
        return SimpleNamespace(as_dict=lambda: body)


def test_genie_client_answers_and_reads_rows() -> None:
    workspace = SimpleNamespace(genie=_FakeGenieApi(), config=SimpleNamespace(host="https://h/"))
    client = GenieSpaceClient(workspace, SPACE, 10)  # type: ignore[arg-type]
    answer = asyncio.run(client.ask("How many?"))
    assert answer["message_id"] == "m1"
    assert answer["deep_link"] == f"https://h/genie/spaces/{SPACE}/conversations/c1"
    rows = asyncio.run(client.query_result("c1", "m1", "a1"))
    assert rows == {"columns": [{"name": "dept"}], "rows": [["Sales"]], "truncated": False}


def test_genie_client_rejects_bad_space_id() -> None:
    with pytest.raises(ValueError):
        GenieSpaceClient(SimpleNamespace(), "not-a-space", 10)  # type: ignore[arg-type]
