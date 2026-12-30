"""The conversation graph: recall memory, supervise agents, respond, save the turn."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, START, StateGraph

from execution_memory.agents.messages import text_of
from execution_memory.agents.observer import RunObserver
from execution_memory.conversation.observer import ChatObserver
from execution_memory.conversation.specialist import Node, Specialist
from execution_memory.conversation.state import ChatState, StepInfo, briefing
from execution_memory.conversation.store import ConversationStore, Turn
from execution_memory.conversation.supervisor import RESPONDER, Supervisor
from execution_memory.conversation.tasks import InstructionTasks
from execution_memory.jsonable import jsonable
from execution_memory.memory.retriever import MemoryRetriever
from execution_memory.okf.bundle import Clock
from execution_memory.okf.serialization import iso

_RESPONDER_PROMPT = (
    "You write the final reply to the user. Use the recalled execution memory, the conversation and the "
    "agents' notes. Be direct and concise; use a small table for data rows. Report only what the agents "
    "actually did: if a run failed or a check failed, say so. When memory shaped the work, name the memory "
    "IDs briefly. Do not mention internal notes."
)


@dataclass(frozen=True)
class TurnResult:
    session_id: str
    answer: str
    steps: list[dict[str, Any]]


class _Recorder:
    """Passes every step to the live observer and keeps a copy to save with the turn."""

    def __init__(self, observer: ChatObserver) -> None:
        self._observer = observer
        self.steps: list[dict[str, Any]] = []

    def step_started(self, node: str, info: StepInfo) -> None:
        self._observer.step_started(node, info)

    def step_finished(self, node: str, info: StepInfo) -> None:
        self.steps.append({"node": node, **jsonable(info)})
        self._observer.step_finished(node, info)

    def run_observer(self, run_id: str, title: str) -> RunObserver:
        return self._observer.run_observer(run_id, title)


class ConversationGraph:
    def __init__(
        self,
        model: BaseChatModel,
        specialists: Sequence[Specialist],
        retriever: MemoryRetriever,
        tasks: InstructionTasks,
        readable_scopes: Sequence[str],
        store: ConversationStore,
        max_calls: int,
        history_turns: int,
        clock: Clock,
    ) -> None:
        self._model = model
        self._specialists = list(specialists)
        self._retriever = retriever
        self._tasks = tasks
        self._scopes = tuple(readable_scopes)
        self._store = store
        self._max_calls = max_calls
        self._history_turns = history_turns
        self._clock = clock

    @property
    def agents(self) -> list[dict[str, str]]:
        return [{"name": s.name, "description": s.description} for s in self._specialists]

    def turn(self, session_id: str, question: str, observer: ChatObserver) -> TurnResult:
        recorder = _Recorder(observer)
        graph = StateGraph(ChatState)
        graph.add_node("recall", _observed("recall", self._recall, recorder))
        supervisor = Supervisor(self._model, self._specialists, self._max_calls)
        graph.add_node("supervisor", _observed("supervisor", supervisor, recorder))
        names = []
        for specialist in self._specialists:
            graph.add_node(specialist.name, _observed(specialist.name, specialist.node(recorder), recorder))
            graph.add_edge(specialist.name, "supervisor")
            names.append(specialist.name)
        graph.add_node(RESPONDER, _observed(RESPONDER, self._respond, recorder))
        graph.add_edge(START, "recall")
        graph.add_edge("recall", "supervisor")
        route: Callable[[ChatState], str] = lambda state: state["next_agent"]
        graph.add_conditional_edges("supervisor", route, [*names, RESPONDER])
        graph.add_edge(RESPONDER, END)
        state = graph.compile().invoke(
            {
                "session_id": session_id,
                "question": question,
                "history": self._store.history(session_id, self._history_turns),
                "notes": [],
                "used": [],
                "task": "",
            }
        )
        self._store.append(session_id, Turn(question, state["answer"], iso(self._clock()), recorder.steps))
        return TurnResult(session_id, state["answer"], recorder.steps)

    def _recall(self, state: ChatState) -> dict[str, Any]:
        probe = self._tasks.build(state["question"])
        found = self._retriever.recall(probe.entities, probe.keywords, self._scopes)
        ids = [str(c.id) for c in found]
        return {
            "memory": self._retriever.render(found),
            "recalled": ids,
            "detail": {"recalled": ids, "history_messages": len(state["history"])},
        }

    def _respond(self, state: ChatState) -> dict[str, Any]:
        answer = text_of(
            self._model.invoke([("system", _RESPONDER_PROMPT), ("user", briefing(state))])
        ).strip()
        if not answer:
            raise RuntimeError("The model returned an empty reply")
        return {"answer": answer, "detail": {"output": answer}}


def _observed(node: str, run: Node, observer: ChatObserver) -> Node:
    """Report each agent call, and keep its `detail` out of the graph state."""

    def wrapped(state: ChatState) -> dict[str, Any]:
        observer.step_started(node, {"task": state.get("task", "")} if node != "supervisor" else {})
        update = dict(run(state))
        observer.step_finished(node, update.pop("detail", {}))
        return update

    return wrapped
