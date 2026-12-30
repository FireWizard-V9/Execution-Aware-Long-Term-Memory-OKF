"""The data-engineering agent: a tool-calling loop over the traced toolkit."""

from __future__ import annotations

import logging
from collections.abc import Sequence

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from langgraph.errors import GraphRecursionError

from execution_memory.agents.messages import text_of
from execution_memory.agents.prompts import ENGINEER

logger = logging.getLogger(__name__)


class Engineer:
    def __init__(self, model: BaseChatModel, max_steps: int) -> None:
        self._model = model
        self._max_steps = max_steps

    def run(self, tools: Sequence[BaseTool], task: str, memory: str, plan: str) -> str:
        agent = create_agent(self._model, tools=list(tools), system_prompt=ENGINEER)
        prompt = f"Task:\n{task}\n\nMemory from earlier runs:\n{memory}\n\nPlan:\n{plan}"
        # Each tool round trip is a model step plus a tool step.
        config = {"recursion_limit": self._max_steps * 2 + 1}
        try:
            messages = agent.invoke({"messages": [("user", prompt)]}, config=config)["messages"]
        except GraphRecursionError:
            logger.warning("Engineer stopped after %d steps without finishing", self._max_steps)
            return f"Stopped at the {self._max_steps}-step limit before finishing."
        return text_of(messages[-1])
