"""State passed between the conversation graph's agents for one turn."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class ChatState(TypedDict):
    session_id: str
    question: str
    history: list[dict[str, str]]
    memory: str
    recalled: list[str]
    notes: Annotated[list[str], operator.add]
    used: Annotated[list[str], operator.add]
    next_agent: str
    task: str
    answer: str


def conversation_text(history: list[dict[str, str]]) -> str:
    return "\n".join(f"{m['role']}: {m['content']}" for m in history) or "(new conversation)"


def briefing(state: ChatState) -> str:
    """The shared context every agent sees."""
    notes = "\n\n".join(state["notes"]) or "(none yet)"
    return (
        f"Execution memory recalled from the OKF bundle:\n{state['memory']}\n\n"
        f"Conversation so far:\n{conversation_text(state['history'])}\n\n"
        f"Notes from other agents this turn:\n{notes}\n\n"
        f"User's message:\n{state['question']}"
    )


StepInfo = dict[str, Any]
