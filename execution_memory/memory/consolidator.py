"""Layer 3: ground candidates in the trace, merge with the bundle, apply checks, write OKF."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from execution_memory.constants import DECISION, EPISODE, EVENT_DECISION, STRATEGY
from execution_memory.execution.trace import ExecutionTrace
from execution_memory.memory.candidates import Candidate
from execution_memory.okf.bundle import Clock, OkfBundle
from execution_memory.okf.concept import Concept, Source, Verification
from execution_memory.okf.ids import ConceptId
from execution_memory.trust.policy import SelfVerificationError, TrustPolicy
from execution_memory.verification.base import VerificationResult

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ConsolidationReport:
    episode: str
    written: tuple[str, ...]
    rejected: tuple[tuple[str, str], ...]
    credited: tuple[str, ...]


@dataclass(frozen=True)
class Scopes:
    project: str
    agent: str

    @property
    def readable(self) -> tuple[str, ...]:
        return (self.project, self.agent)


def _union(a: tuple[str, ...], b: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(a + b))


class Consolidator:
    def __init__(
        self,
        bundle: OkfBundle,
        policy: TrustPolicy,
        author: str,
        stale_after_days: int,
        clock: Clock,
    ) -> None:
        self._bundle = bundle
        self._policy = policy
        self._author = author
        self._stale_after = timedelta(days=stale_after_days)
        self._clock = clock

    def consolidate(
        self,
        trace: ExecutionTrace,
        candidates: Sequence[Candidate],
        checks: Sequence[VerificationResult],
        applied_ids: Sequence[str],
        scopes: Scopes,
    ) -> ConsolidationReport:
        now = self._clock()
        trace_path = self._bundle.write_trace(trace.session_id, trace.to_markdown())
        episode_id = str(self._episode_id(trace, now, scopes))
        written: list[str] = []
        rejected: list[tuple[str, str]] = []
        seen: set[str] = set()
        for candidate in candidates:
            reason = self._grounding_problem(candidate, trace)
            if reason:
                rejected.append((candidate.title, reason))
                continue
            concept = self._to_concept(candidate, trace, trace_path, episode_id, now, scopes)
            if str(concept.id) in seen:
                rejected.append((candidate.title, "duplicate in this run"))
                continue
            seen.add(str(concept.id))
            stored = self._apply_checks(self._merge(concept), checks, now, by_keywords=True)
            self._bundle.save(stored)
            written.append(str(stored.id))
        credited = self._credit_applied(applied_ids, episode_id, checks)
        related = _union(tuple(written), credited)
        self._bundle.save(self._episode(trace, trace_path, episode_id, related, checks, now, scopes))
        for title, reason in rejected:
            logger.info("Rejected candidate %r: %s", title, reason)
        return ConsolidationReport(episode_id, tuple(written), tuple(rejected), credited)

    def _credit_applied(
        self, applied_ids: Sequence[str], episode_id: str, checks: Sequence[VerificationResult]
    ) -> tuple[str, ...]:
        """A strategy the run followed, whose outcome an independent check passed, gains this episode."""
        credited = []
        for concept_id in applied_ids:
            concept = self._bundle.get(concept_id)
            if concept is None or concept.kind != STRATEGY or not self._confirmed(concept, checks):
                continue
            episodes = _union(concept.supporting_episodes, (episode_id,))
            supported = replace(
                concept, supporting_episodes=episodes, related=_union(concept.related, (episode_id,))
            )
            self._bundle.save(self._policy.settle(supported))
            credited.append(concept_id)
        return tuple(credited)

    @staticmethod
    def _confirmed(concept: Concept, checks: Sequence[VerificationResult]) -> bool:
        terms = set(concept.keywords) | set(concept.id.subject.split("-"))
        return any(c.passed and c.covers & terms for c in checks)

    @staticmethod
    def _grounding_problem(candidate: Candidate, trace: ExecutionTrace) -> str | None:
        if not candidate.source_steps:
            return "cites no trace steps"
        if any(trace.event(s) is None for s in candidate.source_steps):
            return "cites a step that does not exist"
        if not any(trace.is_evidence(s) for s in candidate.source_steps):
            return "cites no tool result, error or decision"
        if candidate.kind == DECISION and not any(
            trace.event(s).kind == EVENT_DECISION
            for s in candidate.source_steps  # type: ignore[union-attr]
        ):
            return "decision without a rationale recorded at decision time"
        return None

    @staticmethod
    def _episode_id(trace: ExecutionTrace, now: datetime, scopes: Scopes) -> ConceptId:
        project = scopes.project.split("/")[-1]
        return ConceptId.build(EPISODE, project, now.date().isoformat(), None, trace.session_id)

    def _to_concept(
        self,
        candidate: Candidate,
        trace: ExecutionTrace,
        trace_path: str,
        episode_id: str,
        now: datetime,
        scopes: Scopes,
    ) -> Concept:
        is_strategy = candidate.kind == STRATEGY
        date = now.date().isoformat() if candidate.kind == DECISION else None
        sections = self._recorded_reasoning(candidate, trace)
        return Concept(
            id=ConceptId.build(candidate.kind, candidate.system, candidate.subject, date),
            scope=scopes.agent if is_strategy else scopes.project,
            title=candidate.title,
            status="draft",
            generated_by=self._author,
            generated_at=now,
            sections=sections,
            sources=tuple(
                Source(f"step-{s}", f"{trace_path}#step-{s}", trace.event(s).actor)  # type: ignore[union-attr]
                for s in candidate.source_steps
            ),
            stale_after=now + self._stale_after,
            entities=candidate.entities,
            keywords=candidate.keywords,
            related=(episode_id,),
            supporting_episodes=(episode_id,) if is_strategy else (),
        )

    @staticmethod
    def _recorded_reasoning(candidate: Candidate, trace: ExecutionTrace) -> tuple[tuple[str, str], ...]:
        """A decision's rationale comes from the trace, never from the extractor's retelling."""
        if candidate.kind != DECISION:
            return candidate.sections
        recorded = next(
            trace.event(s) for s in candidate.source_steps if trace.event(s).kind == EVENT_DECISION
        )  # type: ignore[union-attr]
        sections = dict(candidate.sections)
        sections["Choice"] = recorded.summary
        sections["Alternatives"] = " · ".join(recorded.detail.get("alternatives", [])) or "(none recorded)"
        sections["Rationale"] = recorded.detail.get("rationale", "")
        order = ("Context", "Failed attempt", "Choice", "Alternatives", "Rationale", "Outcome", "Remedy")
        ordered = [(k, sections.pop(k)) for k in order if k in sections]
        return tuple(ordered + list(sections.items()))

    def _merge(self, new: Concept) -> Concept:
        existing = self._bundle.get(str(new.id))
        if existing is None:
            return self._policy.settle(new)
        merged = replace(
            existing,
            sources=tuple(dict.fromkeys(existing.sources + new.sources)),
            entities=_union(existing.entities, new.entities),
            keywords=_union(existing.keywords, new.keywords),
            related=_union(existing.related, new.related),
            supporting_episodes=_union(existing.supporting_episodes, new.supporting_episodes),
            stale_after=new.stale_after,
        )
        if new.kind == STRATEGY:
            # Another episode supports the same lesson; the wording stays as first written.
            return self._policy.settle(merged)
        return self._policy.revise(merged, new.sections, new.generated_by, new.generated_at)

    def _apply_checks(
        self, concept: Concept, checks: Sequence[VerificationResult], now: datetime, by_keywords: bool
    ) -> Concept:
        for check in checks:
            if not check.passed or (by_keywords and not self._confirmed(concept, [check])):
                continue
            try:
                concept = self._policy.verify(concept, Verification(check.actor, now))
            except SelfVerificationError as exc:
                logger.warning("Verification refused: %s", exc)
        return concept

    def _episode(
        self,
        trace: ExecutionTrace,
        trace_path: str,
        episode_id: str,
        written: tuple[str, ...],
        checks: Sequence[VerificationResult],
        now: datetime,
        scopes: Scopes,
    ) -> Concept:
        failures = "\n".join(f"- step {e.step}: {e.detail.get('error', e.summary)}" for e in trace.errors())
        outcome = "\n".join(f"- {c.actor}: {'passed' if c.passed else 'failed'} ({c.detail})" for c in checks)
        decisions = trace.count(EVENT_DECISION)
        failed = len(trace.errors())
        run = f"{len(trace.events)} trace steps, {failed} failures, {decisions} decisions recorded."
        sections = (
            ("Task", trace.task),
            ("Run", run),
            ("Failures", failures or "None."),
            ("Outcome", outcome or "No checks ran."),
        )
        episode = Concept(
            id=ConceptId.parse(episode_id),
            scope=scopes.project,
            title=f"Run {trace.session_id}: {trace.task[:60]}",
            status="draft",
            generated_by=self._author,
            generated_at=now,
            sections=sections,
            sources=(Source("trace", trace_path, self._author),),
            related=written,
        )
        return self._apply_checks(self._policy.settle(episode), checks, now, by_keywords=False)
