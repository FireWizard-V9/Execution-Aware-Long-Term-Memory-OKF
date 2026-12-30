"""The supervisor decides which agent works next, or that the team is done (agentbricks routing pattern)."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Sequence
from typing import Any

from langchain_core.language_models import BaseChatModel

from execution_memory.agents.messages import text_of
from execution_memory.conversation.specialist import Specialist
from execution_memory.conversation.state import ChatState, briefing

logger = logging.getLogger(__name__)

RESPONDER = "responder"
_JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


class Supervisor:
    def __init__(self, model: BaseChatModel, specialists: Sequence[Specialist], max_calls: int) -> None:
        self._model = model
        self._max_calls = max_calls
        self._names = {s.name for s in specialists}
        self._roster = "\n".join(f"- {s.name}: {s.description}" for s in specialists)

    def __call__(self, state: ChatState) -> dict[str, Any]:
        if len(state["used"]) >= self._max_calls:
            return self._decision(RESPONDER, "", "agent-call limit reached")
        reply = self._model.invoke([("system", self._instructions()), ("user", briefing(state))])
        choice = _parse(text_of(reply))
        name = choice.get("next", RESPONDER)
        # Each agent works once per turn, whatever the model asks for.
        if name not in self._names - set(state["used"]):
            name = RESPONDER
        return self._decision(name, str(choice.get("task", "")), str(choice.get("reason", "")))

    def _instructions(self) -> str:
        return (
            "You supervise a team of agents:\n"
            f"{self._roster}\n"
            f"- {RESPONDER}: writes the final reply to the user\n\n"
            "Pick who acts next. Send work on analytics-db (tables, loads, SQL, revenue, dashboards) to the "
            "data engineer; questions about company HR data to the Genie agent; questions about what was "
            "learned, past decisions, failures or trust to the memory analyst. Never repeat an agent whose "
            f"work is already in the notes. Small talk, and questions the notes already answer, go to "
            f"{RESPONDER}. A task must make sense on its own, without the conversation: resolve words like "
            "'it' or 'that table' from the conversation. Reply with JSON only: "
            '{"next": "<agent>", "task": "<instruction>", "reason": "<short why>"}'
        )

    @staticmethod
    def _decision(name: str, task: str, reason: str) -> dict[str, Any]:
        return {"next_agent": name, "task": task, "detail": {"next": name, "task": task, "reason": reason}}


def _parse(text: str) -> dict[str, Any]:
    match = _JSON_OBJECT.search(text)
    try:
        parsed = json.loads(match.group()) if match else None
    except json.JSONDecodeError:
        parsed = None
    if not isinstance(parsed, dict):
        logger.warning("Supervisor reply was not JSON; handing over to the responder")
        return {}
    return parsed
