from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from execution_memory.agents.graph import applied_memory
from execution_memory.api.app import create_app
from execution_memory.config import load_settings
from execution_memory.conversation.store import ConversationStore
from execution_memory.demo.claims import FAILED, MIXED, PROVEN, ClaimEvaluator, _verdict
from execution_memory.demo.history import RunHistory
from execution_memory.demo.records import CheckRecord, RunReport
from execution_memory.demo.scenario import build_scenarios
from execution_memory.execution.datasets import dataset_of
from execution_memory.execution.sample_data import generate_orders
from execution_memory.execution.sandbox import SqlSandbox
from execution_memory.okf.bundle import OkfBundle
from execution_memory.services.container import Services
from execution_memory.trust.policy import TrustPolicy
from tests.conftest import fixed_clock
from tests.test_consolidator import LOAD_OK, SCOPES, _consolidator, _decision, _strategy, _trace


def _run(
    run_id: str, mode: str, recalled: tuple[str, ...], errors: int, tools: int, started: str
) -> RunReport:
    return RunReport(
        run_id=run_id,
        scenario="revenue-dashboard",
        title="t",
        project=SCOPES.project,
        mode=mode,
        started_at=started,
        finished_at=started,
        recalled=recalled,
        memory="",
        plan="",
        summary="",
        tool_calls=tools,
        errors=tuple("boom" for _ in range(errors)),
        decisions=0,
        checks=(CheckRecord("process:row-count-check", True, "ok"),),
        written=(),
        rejected=(),
        credited=(),
        episode=None,
        events=(),
    )


def _learned(bundle: OkfBundle) -> list[RunReport]:
    report = _consolidator(bundle).consolidate(
        _trace("s-1"), [_decision(), _strategy()], [LOAD_OK], [], SCOPES
    )
    return [
        _run("s-1", "memory", (), 2, 6, "2026-12-22T10:00:00Z"),
        _run("s-2", "memory", report.written, 0, 4, "2026-12-22T11:00:00Z"),
    ]


def test_claims_are_proven_from_real_bundle(bundle: OkfBundle) -> None:
    claims = {c.key: c for c in ClaimEvaluator(bundle, 2).evaluate(_learned(bundle))}
    for key in ("no-repeat", "less-work", "isolation", "grounded", "rationale", "separation", "earned"):
        assert claims[key].status == PROVEN, (key, claims[key].evidence)


def test_no_repeat_fails_when_memory_does_not_help(bundle: OkfBundle) -> None:
    runs = _learned(bundle)
    runs[1] = replace(runs[1], errors=("boom", "boom", "boom"))
    claims = {c.key: c for c in ClaimEvaluator(bundle, 2).evaluate(runs)}
    assert claims["no-repeat"].status == FAILED


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("BUNDLE_DIR", str(tmp_path / "okf"))
    monkeypatch.setenv("RUNS_DIR", str(tmp_path / "runs"))
    settings = load_settings()
    scenarios = build_scenarios(settings)
    bundle = OkfBundle(settings.bundle_dir, settings.tenant, {}, fixed_clock)
    history = RunHistory(settings.runs_dir)
    for run in _learned(bundle):
        history.save(run)
    sandbox = SqlSandbox(tmp_path / "a.db", {"orders": dataset_of("orders", generate_orders(10, 1, -5))}, 5)
    services = Services(
        settings,
        bundle,
        sandbox,
        TrustPolicy(2),
        None,  # type: ignore[arg-type]
        scenarios,
        history,
        ConversationStore(tmp_path / "conversations"),
        fixed_clock,
        False,
        False,
    )
    return TestClient(create_app(services), base_url="http://localhost")


def test_api_bundle_search_and_claims(client: TestClient) -> None:
    tree = client.get("/api/bundle").json()
    assert {s["scope"] for s in tree["scopes"]} == {"projects/revenue-analytics", "agents/data-eng-agent"}
    assert client.get("/api/search", params={"q": "analytics-db.orders"}).json()[0]["match"] == "entity"
    assert len(client.get("/api/runs").json()) == 2
    detail = client.get("/api/runs/s-2").json()
    assert isinstance(detail["written"], list) and detail["failures"] == 0
    statuses = {c["key"]: c["status"] for c in client.get("/api/claims").json()["claims"]}
    assert statuses["separation"] == PROVEN
    assert client.get("/api/files", params={"path": "../../etc/passwd.md"}).status_code == 404
    session = client.post("/api/conversations").json()["session_id"]
    assert client.get(f"/api/conversations/{session}").json()["turns"] == []
    assert client.post(f"/api/conversations/{session}/messages", json={"message": "hi"}).status_code == 503
    assert client.get("/api/conversations/../../x").status_code == 404


def test_api_review_then_edit_resets_verification(client: TestClient) -> None:
    concept_id = "dec.analytics-db.bulk-load-copy.2026-12-22"
    reviewed = client.post(f"/api/concepts/{concept_id}/review", json={"reviewer": "a.rao"}).json()
    assert reviewed["tier"] == "human-reviewed"
    edited = client.post(
        f"/api/concepts/{concept_id}/revise", json={"editor": "a.rao", "section": "Remedy", "text": "COPY"}
    ).json()
    assert edited["verified"] == [] and edited["status"] == "draft"
    assert edited["generated"]["by"] == "human:a.rao"


def test_mentioning_a_memory_is_not_applying_it() -> None:
    plan = "2. Load with insert (strat.a says COPY, but we follow the runbook).\n**Applied memory:** dec.b"
    assert applied_memory(plan, ["strat.a", "dec.b"]) == ["dec.b"]
    assert applied_memory("1. do it\nApplied memory: none", ["strat.a"]) == []


def test_verdict_is_mixed_when_one_scenario_gets_worse() -> None:
    assert _verdict([True, False], [False, True]) == MIXED
    assert _verdict([True, False], [False, False]) == PROVEN
    assert _verdict([False], [True]) == FAILED
