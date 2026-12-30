from __future__ import annotations

from execution_memory.constants import COVERS_LOAD
from execution_memory.execution.trace import ExecutionTrace
from execution_memory.memory.candidates import Candidate, parse_candidates
from execution_memory.memory.consolidator import Consolidator, Scopes
from execution_memory.memory.retriever import MemoryRetriever
from execution_memory.okf.bundle import OkfBundle
from execution_memory.trust.policy import TrustPolicy
from execution_memory.verification.base import VerificationResult
from tests.conftest import fixed_clock

AGENT = "data-eng-agent/1.0"
SCOPES = Scopes("projects/revenue-analytics", "agents/data-eng-agent")
LOAD_OK = VerificationResult("process:row-count-check", True, "200,000 rows", COVERS_LOAD)


def _trace(session: str) -> ExecutionTrace:
    trace = ExecutionTrace(session, "build the revenue dashboard", fixed_clock)
    trace.record("task", "human:analytics-lead", "build the revenue dashboard")
    trace.record("tool_call", AGENT, "load_sample_orders", {"method": "insert"})
    trace.record("tool_error", AGENT, "load_sample_orders failed", {"error": "statement timeout"})
    trace.record(
        "decision", AGENT, "Use COPY", {"alternatives": ["batch INSERT"], "rationale": "INSERT timed out"}
    )
    trace.record("tool_call", AGENT, "load_sample_orders", {"method": "copy"})
    trace.record("tool_result", AGENT, "load_sample_orders succeeded", {"result": "Loaded 200,000 rows"})
    return trace


def _strategy() -> Candidate:
    return Candidate(
        "strategy",
        "postgres",
        "bulk-load-copy",
        "Use COPY for large loads",
        (("When", "loading >100k rows"), ("Do", "COPY"), ("Why", "INSERT times out")),
        ("analytics-db",),
        ("bulk-load", "copy"),
        (3, 6),
    )


def _decision() -> Candidate:
    return Candidate(
        "decision",
        "analytics-db",
        "bulk-load-copy",
        "Load orders with COPY",
        (
            ("Context", "200k rows"),
            ("Rationale", "invented by the extractor"),
            ("Remedy", "load_sample_orders(method='copy')"),
        ),
        ("analytics-db.orders",),
        ("bulk-load", "copy"),
        (3, 4, 6),
    )


def _consolidator(bundle: OkfBundle) -> Consolidator:
    return Consolidator(bundle, TrustPolicy(2), AGENT, 90, fixed_clock)


def test_grounding_rejects_unsupported_candidates(bundle: OkfBundle) -> None:
    no_steps = Candidate("fact", "analytics-db", "x", "No evidence", (("Knowledge", "?"),), (), (), ())
    fake_step = Candidate("fact", "analytics-db", "y", "Made-up step", (("Knowledge", "?"),), (), (), (99,))
    undeclared = Candidate("decision", "analytics-db", "z", "No rationale", (("Context", "?"),), (), (), (3,))
    report = _consolidator(bundle).consolidate(
        _trace("s-1"), [no_steps, fake_step, undeclared], [LOAD_OK], [], SCOPES
    )
    assert report.written == () and len(report.rejected) == 3
    assert bundle.get(report.episode) is not None


def test_decision_takes_rationale_from_trace_and_is_verified(bundle: OkfBundle) -> None:
    report = _consolidator(bundle).consolidate(_trace("s-1"), [_decision()], [LOAD_OK], [], SCOPES)
    decision = bundle.get(report.written[0])
    assert decision is not None
    assert decision.section("Rationale") == "INSERT timed out"
    assert decision.section("Alternatives") == "batch INSERT"
    assert decision.trust_tier == "machine-confirmed" and decision.status == "stable"
    assert decision.sources[0].resource == "/references/traces/s-1.md#step-3"


def test_strategy_becomes_stable_after_second_episode(bundle: OkfBundle) -> None:
    first = _consolidator(bundle).consolidate(_trace("s-1"), [_strategy()], [LOAD_OK], [], SCOPES)
    strategy = bundle.get(first.written[0])
    assert strategy is not None and strategy.scope == "agents/data-eng-agent" and strategy.status == "draft"
    second = _consolidator(bundle).consolidate(_trace("s-2"), [_strategy()], [LOAD_OK], [], SCOPES)
    strategy = bundle.get(second.written[0])
    assert strategy is not None and strategy.status == "stable"
    assert len(strategy.supporting_episodes) == 2


def test_retriever_ranks_and_skips_episodes(bundle: OkfBundle) -> None:
    _consolidator(bundle).consolidate(_trace("s-1"), [_decision(), _strategy()], [LOAD_OK], [], SCOPES)
    found = MemoryRetriever(bundle, 5).recall(["analytics-db"], ["copy"], SCOPES.readable)
    assert [c.kind for c in found] == ["decision", "strategy"]
    other_project = Scopes("projects/catalog-sync", "agents/data-eng-agent")
    shared = MemoryRetriever(bundle, 5).recall(["analytics-db"], ["copy"], other_project.readable)
    assert [c.kind for c in shared] == ["strategy"]


def test_parse_candidates_skips_malformed_items() -> None:
    reply = (
        'Here: [{"type": "fact", "system": "a", "subject": "b", "title": "t", "sections": {"K": "v"},'
        ' "source_steps": [2]}, {"type": "episode"}]'
    )
    assert len(parse_candidates(reply)) == 1


def test_applied_strategy_gains_episode_when_check_passes(bundle: OkfBundle) -> None:
    first = _consolidator(bundle).consolidate(_trace("s-1"), [_strategy()], [LOAD_OK], [], SCOPES)
    strategy_id = first.written[0]
    second = _consolidator(bundle).consolidate(_trace("s-2"), [], [LOAD_OK], [strategy_id], SCOPES)
    assert second.credited == (strategy_id,)
    strategy = bundle.get(strategy_id)
    assert strategy is not None and strategy.status == "stable"
    failed = VerificationResult("process:row-count-check", False, "rows missing", COVERS_LOAD)
    third = _consolidator(bundle).consolidate(_trace("s-3"), [], [failed], [strategy_id], SCOPES)
    assert third.credited == ()
