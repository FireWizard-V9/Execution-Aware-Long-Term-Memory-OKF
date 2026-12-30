"""The team's LangGraph flow: recall -> plan -> engineer -> review -> curate."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from langgraph.graph import END, START, StateGraph

from execution_memory.agents.curator import Curator
from execution_memory.agents.engineer import Engineer
from execution_memory.agents.observer import RunObserver
from execution_memory.agents.planner import Planner
from execution_memory.agents.reviewer import Reviewer
from execution_memory.agents.state import RunState, Task
from execution_memory.constants import EVENT_TASK
from execution_memory.execution.tools import DataEngineeringToolkit
from execution_memory.execution.trace import ExecutionTrace
from execution_memory.memory.retriever import MemoryRetriever
from execution_memory.okf.bundle import Clock

ToolkitFactory = Callable[[ExecutionTrace, Task], DataEngineeringToolkit]
Node = Callable[[RunState], dict[str, Any]]

STAGES = ("recall", "plan", "engineer", "review", "curate")
NO_MEMORY = "(memory is switched off for this baseline run)"
_APPLIED_LINE = re.compile(r"^[\s*_]*applied memory[\s*_]*:(.*)$", re.IGNORECASE | re.MULTILINE)


@dataclass(frozen=True)
class RunResult:
    trace: ExecutionTrace
    state: RunState


@dataclass(frozen=True)
class TeamMembers:
    retriever: MemoryRetriever
    planner: Planner
    engineer: Engineer
    reviewer: Reviewer
    curator: Curator


class TeamGraph:
    def __init__(
        self, members: TeamMembers, toolkit_for: ToolkitFactory, requester: str, clock: Clock
    ) -> None:
        self._m = members
        self._toolkit_for = toolkit_for
        self._requester = requester
        self._clock = clock

    def run(self, task: Task, session_id: str, use_memory: bool, observer: RunObserver) -> RunResult:
        """A baseline run (use_memory=False) neither reads nor writes memory, for a fair comparison."""
        trace = ExecutionTrace(session_id, task.text, self._clock)
        trace.subscribe(observer.trace_event)
        trace.record(EVENT_TASK, self._requester, task.title)
        toolkit = self._toolkit_for(trace, task)
        nodes = {
            "recall": self._recall(task) if use_memory else self._no_recall,
            "plan": self._plan,
            "engineer": self._engineer(toolkit),
            "review": self._review(toolkit, trace, task),
        }
        if use_memory:
            nodes["curate"] = self._curate(task, trace)
        graph = StateGraph(RunState)
        previous = START
        for name, node in nodes.items():
            graph.add_node(name, _observed(name, node, observer))
            graph.add_edge(previous, name)
            previous = name
        graph.add_edge(previous, END)
        state = graph.compile().invoke({"task": task.text, "consolidation": None})
        return RunResult(trace, state)

    def _recall(self, task: Task) -> Node:
        def node(_state: RunState) -> dict[str, Any]:
            found = self._m.retriever.recall(task.entities, task.keywords, task.scopes.readable)
            return {"memory": self._m.retriever.render(found), "recalled": [str(c.id) for c in found]}

        return node

    @staticmethod
    def _no_recall(_state: RunState) -> dict[str, Any]:
        return {"memory": NO_MEMORY, "recalled": []}

    def _plan(self, state: RunState) -> dict[str, Any]:
        return {"plan": self._m.planner.plan(state["task"], state["memory"])}

    def _engineer(self, toolkit: DataEngineeringToolkit) -> Node:
        def node(state: RunState) -> dict[str, Any]:
            summary = self._m.engineer.run(toolkit.tools(), state["task"], state["memory"], state["plan"])
            return {"summary": summary}

        return node

    def _review(self, toolkit: DataEngineeringToolkit, trace: ExecutionTrace, task: Task) -> Node:
        return lambda _state: {"checks": self._m.reviewer.review(toolkit.outcome, trace, task.checks)}

    def _curate(self, task: Task, trace: ExecutionTrace) -> Node:
        def node(state: RunState) -> dict[str, Any]:
            known = self._m.retriever.known_ids(task.scopes.readable)
            applied = applied_memory(state["plan"], state["recalled"])
            report = self._m.curator.curate(
                trace, state["checks"], task.entities, known, applied, task.scopes
            )
            return {"consolidation": report}

        return node


def _observed(stage: str, node: Node, observer: RunObserver) -> Node:
    def run(state: RunState) -> dict[str, Any]:
        observer.stage_started(stage)
        update = node(state)
        observer.stage_finished(stage, update)
        return update

    return run


def applied_memory(plan: str, recalled: Sequence[str]) -> list[str]:
    """IDs the planner declares it follows; mentioning a memory only to set it aside is not applying it."""
    declared = " ".join(m.group(1) for m in _APPLIED_LINE.finditer(plan))
    return [i for i in recalled if i in declared]
