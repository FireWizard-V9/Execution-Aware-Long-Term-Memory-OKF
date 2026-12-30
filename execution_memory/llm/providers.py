"""Builds the one chat model every agent shares, from whichever provider is configured."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Protocol

from langchain_core.language_models import BaseChatModel

from execution_memory.config import LlmSettings
from execution_memory.constants import PROVIDER_DATABRICKS, PROVIDER_OPENROUTER

if TYPE_CHECKING:
    from databricks.sdk import WorkspaceClient

logger = logging.getLogger(__name__)


class ChatProvider(Protocol):
    def chat_model(self) -> BaseChatModel: ...


class DatabricksProvider:
    """A model serving endpoint called through the Databricks AI Gateway."""

    def __init__(self, llm: LlmSettings, workspace: Callable[[], WorkspaceClient]) -> None:
        self._llm = llm
        self._workspace = workspace

    def chat_model(self) -> BaseChatModel:
        # Imported here so an OpenRouter-only setup never loads the Databricks stack.
        from databricks_langchain import ChatDatabricks

        return ChatDatabricks(
            endpoint=self._llm.model,
            use_ai_gateway=True,
            workspace_client=self._workspace(),
            temperature=0,
            max_tokens=self._llm.max_tokens,
            timeout=self._llm.timeout_seconds,
        )


class OpenRouterProvider:
    """Any OpenRouter model (for example openai/gpt-4o-mini) through its OpenAI-compatible API."""

    def __init__(self, llm: LlmSettings) -> None:
        self._llm = llm

    def chat_model(self) -> BaseChatModel:
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=self._llm.model,
            api_key=self._llm.api_key,
            base_url=self._llm.base_url,
            temperature=0,
            max_tokens=self._llm.max_tokens,
            timeout=self._llm.timeout_seconds,
        )


def build_chat_model(llm: LlmSettings, workspace: Callable[[], WorkspaceClient]) -> BaseChatModel:
    providers: dict[str, Callable[[], ChatProvider]] = {
        PROVIDER_DATABRICKS: lambda: DatabricksProvider(llm, workspace),
        PROVIDER_OPENROUTER: lambda: OpenRouterProvider(llm),
    }
    logger.info("Chat model: %s via %s", llm.model, llm.provider)
    return providers[llm.provider]().chat_model()
