from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from execution_memory.conversation.graph import ConversationGraph
from execution_memory.conversation.observer import ChatObserver, NullChatObserver
from execution_memory.conversation.state import ChatState
from execution_memory.conversation.store import ConversationStore
from execution_memory.conversation.tasks import InstructionTasks
from execution_memory.memory.retriever import MemoryRetriever
from execution_memory.okf.bundle import OkfBundle
from tests.conftest import fixed_clock


class EchoSpecialist:
    name = "echo"
    description = "repeats its task"

    def node(self, _observer: ChatObserver) -> Callable[[ChatState], dict[str, Any]]:
        return lambda state: {
            "notes": [f"[echo] {state['task']}"],
            "used": ["echo"],
            "detail": {"output": state["task"]},
        }


def _model(*replies: str) -> GenericFakeChatModel:
    return GenericFakeChatModel(messages=iter([AIMessage(content=r) for r in replies]))


def _graph(bundle: OkfBundle, store: ConversationStore, model: GenericFakeChatModel) -> ConversationGraph:
    return ConversationGraph(
        model=model,
        specialists=[EchoSpecialist()],
        retriever=MemoryRetriever(bundle, 5),
        tasks=InstructionTasks("data-eng-agent", 2.0),
        readable_scopes=["projects/workbench", "agents/data-eng-agent"],
        store=store,
        max_calls=3,
        history_turns=4,
        clock=fixed_clock,
    )


def test_turn_routes_through_supervisor_and_saves(bundle: OkfBundle, tmp_path: Path) -> None:
    store = ConversationStore(tmp_path / "c")
    model = _model(
        '{"next": "echo", "task": "say hi", "reason": "test"}', '{"next": "responder"}', "Hi there"
    )
    result = _graph(bundle, store, model).turn("c-0000000a", "please greet", NullChatObserver())
    assert result.answer == "Hi there"
    assert [s["node"] for s in result.steps] == ["recall", "supervisor", "echo", "supervisor", "responder"]
    assert result.steps[1]["next"] == "echo" and result.steps[1]["reason"] == "test"
    assert store.history("c-0000000a", 4) == [
        {"role": "user", "content": "please greet"},
        {"role": "assistant", "content": "Hi there"},
    ]


def test_unknown_agent_and_bad_json_go_to_responder(bundle: OkfBundle, tmp_path: Path) -> None:
    model = _model('{"next": "nobody", "task": "x"}', "done")
    steps = (
        _graph(bundle, ConversationStore(tmp_path / "c"), model)
        .turn("c-0000000b", "hi", NullChatObserver())
        .steps
    )
    assert [s["node"] for s in steps] == ["recall", "supervisor", "responder"]


def test_instruction_tasks_infer_project_and_checks() -> None:
    task = InstructionTasks("data-eng-agent", 2.0).build(
        "Load the products and publish a dashboard by category"
    )
    assert task.scopes.project == "projects/catalog-sync"
    assert set(task.checks) == {"row-count", "dashboard"}
    assert "analytics-db.products" in task.entities
    assert InstructionTasks("data-eng-agent", 2.0).build("hello there").scopes.project == "projects/workbench"
