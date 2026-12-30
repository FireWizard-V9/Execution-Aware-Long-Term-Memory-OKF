"""Turns the task and recalled memory into a short plan."""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel

from execution_memory.agents.messages import text_of
from execution_memory.agents.prompts import PLANNER


class Planner:
    def __init__(self, model: BaseChatModel) -> None:
        self._model = model

    def plan(self, task: str, memory: str) -> str:
        prompt = f"Task:\n{task}\n\nMemory from earlier runs:\n{memory}"
        return text_of(self._model.invoke([("system", PLANNER), ("user", prompt)]))
