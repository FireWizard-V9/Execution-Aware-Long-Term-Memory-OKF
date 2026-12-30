"""Genie agent: answers from tables through a Genie Space (same behaviour as agentbricks' GenieSpecialist)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any, Protocol

from execution_memory.conversation.observer import ChatObserver
from execution_memory.conversation.state import ChatState


class DataAgent(Protocol):
    """The part of GenieSpaceClient this specialist uses."""

    async def ask(self, question: str) -> dict[str, Any]: ...
    async def query_result(
        self, conversation_id: str, message_id: str, attachment_id: str
    ) -> dict[str, Any]: ...


class GenieSpecialist:
    name = "genie_agent"
    description = (
        "answers questions about company data (employees, departments, salaries, attrition, leave, "
        "performance reviews, projects, training) by running SQL through Databricks Genie; give it "
        "one self-contained data question"
    )

    def __init__(self, genie: DataAgent, max_rows: int) -> None:
        self._genie = genie
        self._max_rows = max_rows

    def node(self, _observer: ChatObserver) -> Callable[[ChatState], dict[str, Any]]:
        def run(state: ChatState) -> dict[str, Any]:
            question = state["task"] or state["question"]
            result = asyncio.run(self._answer(question))
            return {
                "notes": [f"[{self.name}] {_note(result)}"],
                "used": [self.name],
                "detail": {"task": question, **result},
            }

        return run

    async def _answer(self, question: str) -> dict[str, Any]:
        message = await self._genie.ask(question)
        result: dict[str, Any] = {
            "status": message.get("status"),
            "genie_link": message.get("deep_link"),
            "output": "",
        }
        if result["status"] != "COMPLETED":
            result["output"] = f"Genie did not return an answer (status {result['status']})."
            return result
        for attachment in message.get("attachments") or []:
            if "text" in attachment:
                result["output"] += attachment["text"].get("content", "")
            if "query" in attachment:
                result["sql"] = attachment["query"].get("query")
                result["output"] += attachment["query"].get("description", "")
                await self._add_rows(result, message, attachment["attachment_id"])
        return result

    async def _add_rows(self, result: dict[str, Any], message: dict[str, Any], attachment_id: str) -> None:
        data = await self._genie.query_result(
            message["conversation_id"], message["message_id"], attachment_id
        )
        result["columns"] = [column["name"] for column in data["columns"]]
        result["rows"] = data["rows"][: self._max_rows]
        result["truncated"] = data["truncated"] or len(data["rows"]) > self._max_rows


def _note(result: dict[str, Any]) -> str:
    note = result["output"]
    if "rows" in result:
        note += f"\nColumns: {result['columns']}\nRows: {result['rows']}"
        if result["truncated"]:
            note += "\n(Only the first rows are shown.)"
    return note
