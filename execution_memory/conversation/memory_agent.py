"""Memory analyst: answers questions about what the agents have learned, by reading the OKF bundle."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool, StructuredTool

from execution_memory.agents.messages import text_of
from execution_memory.conversation.observer import ChatObserver
from execution_memory.conversation.state import ChatState, briefing
from execution_memory.okf.bundle import OkfBundle

_INSTRUCTIONS = (
    "You answer questions about the team's execution memory, stored as OKF concepts (facts, decisions, "
    "episodes, strategies). Search first, then read the concepts you cite. Always give each concept's ID, "
    "status and trust tier, and say who verified it. Never invent memory that the tools did not return."
)


class MemorySpecialist:
    name = "memory_analyst"
    description = (
        "answers questions about what the agents have learned: past decisions and why, known facts about "
        "systems, reusable strategies, past runs and failures, and how trusted each memory is; reads the OKF "
        "bundle, does not run any work"
    )

    def __init__(self, model: BaseChatModel, bundle: OkfBundle, result_limit: int) -> None:
        self._model = model
        self._bundle = bundle
        self._limit = result_limit

    def node(self, _observer: ChatObserver) -> Callable[[ChatState], dict[str, Any]]:
        def run(state: ChatState) -> dict[str, Any]:
            agent = create_agent(self._model, tools=self._tools(), system_prompt=_INSTRUCTIONS)
            prompt = (
                f"{briefing(state)}\n\nYour task from the supervisor: {state['task'] or state['question']}"
            )
            messages = agent.invoke({"messages": [("user", prompt)]})["messages"]
            output = text_of(messages[-1])
            calls = _tool_calls(messages)
            ran = ", ".join(c["tool"] for c in calls) or "none"
            return {
                "notes": [f"[{self.name}] {output}\n(tools actually run: {ran})"],
                "used": [self.name],
                "detail": {"task": state["task"], "output": output, "tool_calls": calls},
            }

        return run

    def _tools(self) -> list[BaseTool]:
        return [
            StructuredTool.from_function(
                self.search_memory, name="search_memory", description=self.search_memory.__doc__
            ),
            StructuredTool.from_function(
                self.read_memory, name="read_memory", description=self.read_memory.__doc__
            ),
        ]

    def search_memory(self, words: str) -> str:
        """Find memory concepts whose ID, title, keywords or entities match any of these words."""
        terms = set(words.lower().split())
        found = {str(c.id): c for c in self._bundle.search_keywords(terms)}
        for term in terms:
            found.update({str(c.id): c for c in self._bundle.find_by_entity(term)})
        lines = [
            f"{i} [{c.kind}, {c.status}, {c.trust_tier}] {c.title}"
            for i, c in list(found.items())[: self._limit]
        ]
        return "\n".join(lines) or "No memory matches."

    def read_memory(self, concept_id: str) -> str:
        """Read one concept in full: its sections, who wrote and verified it, and its evidence."""
        c = self._bundle.get(concept_id.strip())
        if c is None:
            return f"No concept {concept_id}."
        sections = "\n".join(f"{name}: {text}" for name, text in c.sections)
        verified = ", ".join(v.by for v in c.verified) or "nobody yet"
        sources = ", ".join(s.resource for s in c.sources) or "none"
        return (
            f"{c.id} ({c.kind}, {c.status}, {c.trust_tier}) in {c.scope}\n{c.title}\n{sections}\n"
            f"Written by {c.generated_by}; verified by {verified}; evidence: {sources}; "
            f"supporting runs: {len(c.supporting_episodes)}"
        )


def _tool_calls(messages: list[Any]) -> list[dict[str, Any]]:
    results = {m.tool_call_id: text_of(m) for m in messages if m.type == "tool"}
    return [
        {"tool": call["name"], "args": call["args"], "result": results.get(call["id"], "")}
        for m in messages
        if m.type == "ai"
        for call in getattr(m, "tool_calls", None) or []
    ]
