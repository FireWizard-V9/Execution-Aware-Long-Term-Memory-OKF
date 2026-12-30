"""HTTP routes: overview, runs and live jobs, the OKF bundle, review actions and the proof page."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from execution_memory.agents.graph import STAGES
from execution_memory.api.jobs import JobManager
from execution_memory.api.views import bundle_file, bundle_tree, concept_detail, run_summary, search
from execution_memory.demo.claims import ClaimEvaluator
from execution_memory.demo.runner import PROOF_SEQUENCE, DemoRunner, RunRequest
from execution_memory.jsonable import jsonable
from execution_memory.okf.actors import human_actor
from execution_memory.okf.concept import Concept, Verification
from execution_memory.services.container import Services

_PERSON_ID = r"^[a-z0-9][a-z0-9._-]{0,40}$"


class RunBody(BaseModel):
    scenario: str
    use_memory: bool = True


class ProofBody(BaseModel):
    reset_first: bool = True


class ReviewBody(BaseModel):
    reviewer: str = Field(pattern=_PERSON_ID)


class MessageBody(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class ReviseBody(BaseModel):
    editor: str = Field(pattern=_PERSON_ID)
    section: str = Field(min_length=1, max_length=60)
    text: str = Field(min_length=1, max_length=4000)


def build_router(services: Services, runner: DemoRunner, jobs: JobManager) -> APIRouter:
    router = APIRouter(prefix="/api")
    claims = ClaimEvaluator(services.bundle, services.settings.strategy_min_episodes)

    def concept_or_404(concept_id: str) -> Concept:
        concept = services.bundle.get(concept_id)
        if concept is None:
            raise HTTPException(404, f"no concept {concept_id}")
        return concept

    def now() -> datetime:
        return services.clock()

    @router.get("/overview")
    def overview() -> dict[str, Any]:
        s = services.settings
        return {
            "model": s.llm.label,
            "tenant": s.tenant,
            "agent": f"{s.agent_role}/{s.agent_version}",
            "genie_verifier_enabled": services.genie_verifier_enabled,
            "genie_agent_enabled": services.genie_agent_enabled,
            "agents": services.conversation.agents if services.conversation else [],
            "budget_seconds": s.dashboard_budget_seconds,
            "insert_timeout_rows": s.insert_timeout_rows,
            "strategy_min_episodes": s.strategy_min_episodes,
            "stages": list(STAGES),
            "scenarios": [
                {
                    "key": t.key,
                    "title": t.title,
                    "project": t.scopes.project,
                    "agent_scope": t.scopes.agent,
                    "text": t.text,
                    "checks": list(t.checks),
                    "entities": list(t.entities),
                }
                for t in services.scenarios.values()
            ],
            "proof_sequence": [asdict(r) for r in PROOF_SEQUENCE],
            "active_job": jobs.active_id(),
        }

    @router.post("/runs", status_code=202)
    def start_run(body: RunBody) -> dict[str, Any]:
        if body.scenario not in services.scenarios:
            raise HTTPException(404, f"unknown scenario {body.scenario}")
        mode = "with memory" if body.use_memory else "baseline"
        job = jobs.start_runs(
            f"{body.scenario} ({mode})", [RunRequest(body.scenario, body.use_memory)], False
        )
        return {"job_id": job.id}

    @router.post("/proof", status_code=202)
    def start_proof(body: ProofBody) -> dict[str, Any]:
        return {"job_id": jobs.start_runs("Full proof sequence", PROOF_SEQUENCE, body.reset_first).id}

    @router.get("/jobs/{job_id}")
    def job(job_id: str) -> dict[str, Any]:
        snapshot = jobs.snapshot(job_id)
        if snapshot is None:
            raise HTTPException(404, f"no job {job_id}")
        return snapshot

    @router.get("/runs")
    def runs() -> list[dict[str, Any]]:
        return [run_summary(r) for r in services.history.all()]

    @router.get("/runs/{run_id}")
    def run(run_id: str) -> dict[str, Any]:
        report = services.history.get(run_id)
        if report is None:
            raise HTTPException(404, f"no run {run_id}")
        return {**run_summary(report), **jsonable(report)}

    @router.get("/bundle")
    def bundle() -> dict[str, Any]:
        return bundle_tree(services.bundle, list(services.bundle.all()))

    @router.get("/concepts/{concept_id}")
    def concept(concept_id: str) -> dict[str, Any]:
        return concept_detail(concept_or_404(concept_id), services.bundle, list(services.bundle.all()))

    @router.get("/files")
    def file(path: str) -> dict[str, str]:
        try:
            found = bundle_file(services.bundle, path)
        except FileNotFoundError as exc:
            raise HTTPException(404, f"no bundle file {path}") from exc
        return {"path": path, "markdown": found.read_text(encoding="utf-8")}

    @router.get("/search")
    def find(q: str) -> list[dict[str, Any]]:
        return search(services.bundle, list(services.bundle.all()), q)

    @router.post("/concepts/{concept_id}/review")
    def review(concept_id: str, body: ReviewBody) -> dict[str, Any]:
        def act() -> dict[str, Any]:
            reviewed = services.policy.verify(
                concept_or_404(concept_id), Verification(human_actor(body.reviewer), now())
            )
            services.bundle.save(reviewed)
            return concept(concept_id)

        return jobs.guard(act)

    @router.post("/concepts/{concept_id}/revise")
    def revise(concept_id: str, body: ReviseBody) -> dict[str, Any]:
        def act() -> dict[str, Any]:
            current = concept_or_404(concept_id)
            sections = dict(current.sections)
            sections[body.section] = body.text
            revised = services.policy.revise(
                current, tuple(sections.items()), human_actor(body.editor), now()
            )
            services.bundle.save(revised)
            return concept(concept_id)

        return jobs.guard(act)

    @router.get("/claims")
    def proof() -> dict[str, Any]:
        history = services.history.all()
        return {"claims": jsonable(claims.evaluate(history)), "runs": [run_summary(r) for r in history]}

    @router.get("/conversations")
    def conversations() -> list[dict[str, Any]]:
        return [
            {"session_id": c.session_id, "title": c.title, "created_at": c.created_at, "turns": len(c.turns)}
            for c in services.conversations.all()
        ]

    @router.post("/conversations", status_code=201)
    def new_conversation() -> dict[str, str]:
        return {"session_id": services.conversations.new_id()}

    @router.get("/conversations/{session_id}")
    def conversation(session_id: str) -> dict[str, Any]:
        try:
            found = services.conversations.get(session_id)
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from exc
        return jsonable(found) if found else {"session_id": session_id, "title": "", "turns": []}

    @router.post("/conversations/{session_id}/messages", status_code=202)
    def send(session_id: str, body: MessageBody) -> dict[str, Any]:
        if services.conversation is None:
            raise HTTPException(503, "the conversation team is not configured")
        try:
            services.conversations.get(session_id)
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from exc
        return {"job_id": jobs.start_turn(services.conversation.turn, session_id, body.message.strip()).id}

    @router.post("/reset")
    def reset() -> dict[str, str]:
        jobs.guard(runner.reset)
        return {"status": "memory, sandbox and run history cleared"}

    return router
