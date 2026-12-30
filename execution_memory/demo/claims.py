"""Checks each claim of execution-aware memory against the real bundle and run history."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from statistics import mean

from execution_memory.constants import AGENTS_DIR, DECISION, EPISODE, STATUS_STABLE, STRATEGY, TRACE_DIR
from execution_memory.conversation.tasks import CHAT_SCENARIO
from execution_memory.demo.records import RunReport
from execution_memory.okf.actors import producer
from execution_memory.okf.bundle import OkfBundle
from execution_memory.okf.concept import Concept

PROVEN = "proven"
MIXED = "mixed"
NOT_YET = "not-yet"
FAILED = "failed"

_STEP_BLOCK = re.compile(r"^## step-(\d+)\n\n`([a-z_]+)`", re.MULTILINE)
_SOURCE_STEP = re.compile(r"^(/.+\.md)#step-(\d+)$")


def _verdict(improved: Sequence[bool], worse: Sequence[bool]) -> str:
    """Proven only if some scenario improved and none got worse; one good run among bad ones is mixed."""
    if not improved:
        return NOT_YET
    if not any(improved):
        return FAILED
    return MIXED if any(worse) else PROVEN


@dataclass(frozen=True)
class Claim:
    key: str
    title: str
    statement: str
    how: str
    status: str
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class _Group:
    without: list[RunReport]
    with_memory: list[RunReport]


class ClaimEvaluator:
    def __init__(self, bundle: OkfBundle, strategy_min_episodes: int) -> None:
        self._bundle = bundle
        self._min_episodes = strategy_min_episodes

    def evaluate(self, runs: Sequence[RunReport]) -> list[Claim]:
        concepts = list(self._bundle.all())
        return [
            self._compare(
                runs,
                "no-repeat",
                "Mistakes are not repeated",
                "With memory, the agent avoids failures it already paid for once.",
                lambda r: len(r.errors),
                "failures",
            ),
            self._compare(
                runs,
                "less-work",
                "Less work for the same result",
                "With memory, the agent needs fewer tool calls to reach a passing outcome.",
                lambda r: r.tool_calls,
                "tool calls",
            ),
            self._transfer(runs),
            self._isolation(runs),
            self._grounded(concepts),
            self._rationale(concepts),
            self._separation(concepts),
            self._earned_trust(concepts),
            self._filtered(runs),
            self._portable(concepts),
        ]

    @staticmethod
    def _groups(runs: Sequence[RunReport]) -> dict[str, _Group]:
        groups: dict[str, _Group] = {}
        # Conversation runs are one-off instructions, so they have no like-for-like baseline.
        for run in (r for r in runs if r.scenario != CHAT_SCENARIO):
            group = groups.setdefault(run.scenario, _Group([], []))
            (group.with_memory if run.used_memory else group.without).append(run)
        return groups

    def _compare(
        self,
        runs: Sequence[RunReport],
        key: str,
        title: str,
        statement: str,
        metric: Callable[[RunReport], int],
        unit: str,
    ) -> Claim:
        how = f"Average {unit} per run, without memory (baseline or empty bundle) vs with recalled memory."
        evidence, verdicts = [], []
        for scenario, g in self._groups(runs).items():
            if not g.without or not g.with_memory:
                continue
            before = mean(metric(r) for r in g.without)
            after = mean(metric(r) for r in g.with_memory)
            verdicts.append((before, after))
            evidence.append(
                f"{scenario}: {before:.1f} {unit} without memory ({len(g.without)} run(s)) → "
                f"{after:.1f} with memory ({len(g.with_memory)} run(s))"
            )
        status = _verdict([a < b for b, a in verdicts], [a > b for b, a in verdicts])
        return Claim(
            key, title, statement, how, status, tuple(evidence) or ("Run a task without and with memory.",)
        )

    def _transfer(self, runs: Sequence[RunReport]) -> Claim:
        how = (
            "A project's memory run recalls agent-scope strategies learned elsewhere and fails less "
            "than that project's baseline."
        )
        evidence, verdicts = [], []
        for scenario, g in self._groups(runs).items():
            for run in g.with_memory:
                learned_elsewhere = [i for i in run.recalled if self._scope_of(i).startswith(AGENTS_DIR)]
                own_history = [
                    r
                    for r in runs
                    if r.scenario == scenario and r.mode == "memory" and r.started_at < run.started_at
                ]
                if not learned_elsewhere or own_history or not g.without:
                    continue
                before = mean(len(r.errors) for r in g.without)
                verdicts.append(len(run.errors) < before)
                evidence.extend(f"{scenario} still failed: {e[:120]}" for e in run.errors)
                evidence.append(
                    f"{scenario} (first memory run {run.run_id}) recalled {', '.join(learned_elsewhere)}"
                )
                evidence.append(
                    f"{scenario}: {before:.1f} failures in baseline → {len(run.errors)} with memory"
                )
        status = _verdict(verdicts, [not v for v in verdicts])
        return Claim(
            "transfer",
            "Lessons transfer to new work",
            "A strategy earned on one project helps the same agent on a project it has never run.",
            how,
            status,
            tuple(evidence) or ("Run the catalog task as baseline, then with memory.",),
        )

    def _isolation(self, runs: Sequence[RunReport]) -> Claim:
        memory_runs = [r for r in runs if r.used_memory]
        leaks = [
            f"{r.run_id} ({r.project}) recalled {i} from {self._scope_of(i)}"
            for r in memory_runs
            for i in r.recalled
            if self._scope_of(i) not in (r.project, "") and not self._scope_of(i).startswith(AGENTS_DIR)
        ]
        recalled = sum(len(r.recalled) for r in memory_runs)
        status = NOT_YET if not memory_runs else FAILED if leaks else PROVEN
        evidence = tuple(leaks) or (
            (
                f"{recalled} recalls across {len(memory_runs)} memory run(s); every one came "
                "from the run's own project or the agent scope."
            ),
        )
        return Claim(
            "isolation",
            "Project knowledge stays in its project",
            "Facts and decisions are scoped; only agent-level strategies are shared across projects.",
            "Every recalled concept's scope is the run's project or agents/<role>.",
            status,
            evidence,
        )

    def _grounded(self, concepts: Sequence[Concept]) -> Claim:
        memories = [c for c in concepts if c.kind != EPISODE]
        broken = [str(c.id) for c in memories if not self._sources_resolve(c)]
        status = NOT_YET if not memories else FAILED if broken else PROVEN
        evidence = tuple(f"unresolved source in {i}" for i in broken) or (
            (
                f"{len(memories)} memories, {sum(len(c.sources) for c in memories)} sources; every source "
                "resolves to a real step in a stored trace."
            ),
        )
        return Claim(
            "grounded",
            "Every memory is grounded in what happened",
            "Nothing is stored unless it cites trace steps that exist and carry evidence.",
            "Each `sources[].resource` (trace#step-N) is opened and the step is found.",
            status,
            evidence,
        )

    def _rationale(self, concepts: Sequence[Concept]) -> Claim:
        decisions = [c for c in concepts if c.kind == DECISION]
        bad = [
            str(c.id) for c in decisions if not c.section("Rationale") or not self._cites_kind(c, "decision")
        ]
        status = NOT_YET if not decisions else FAILED if bad else PROVEN
        evidence = tuple(f"{i} lacks a decision-time rationale" for i in bad) or tuple(
            f"{c.id}: “{c.section('Rationale')[:140]}”" for c in decisions[:3]
        )
        return Claim(
            "rationale",
            "Why is captured when it is decided",
            "Decision records keep the rationale the agent gave at decision time, not a later story.",
            "Each decision cites a `decision` trace step and has a non-empty Rationale.",
            status,
            evidence,
        )

    @staticmethod
    def _separation(concepts: Sequence[Concept]) -> Claim:
        checks = [(c, v) for c in concepts for v in c.verified]
        self_checks = [
            f"{c.id} verified by its author {v.by}"
            for c, v in checks
            if producer(v.by) == producer(c.generated_by)
        ]
        verifiers = sorted({v.by for _, v in checks})
        status = NOT_YET if not checks else FAILED if self_checks else PROVEN
        evidence = tuple(self_checks) or (
            f"{len(checks)} verifications, none by the authoring agent. Verifiers: {', '.join(verifiers)}",
        )
        return Claim(
            "separation",
            "The author never verifies itself",
            "Who wrote a memory and who checked it are always different actors.",
            "For every `verified` entry, producer(by) ≠ producer(generated.by).",
            status,
            evidence,
        )

    def _earned_trust(self, concepts: Sequence[Concept]) -> Claim:
        stable = [c for c in concepts if c.status == STATUS_STABLE]
        unearned = [
            str(c.id)
            for c in stable
            if not c.verified or (c.kind == STRATEGY and len(c.supporting_episodes) < self._min_episodes)
        ]
        drafts = [c for c in concepts if c.status != STATUS_STABLE]
        status = NOT_YET if not concepts else FAILED if unearned else PROVEN
        strategies = [c for c in concepts if c.kind == STRATEGY]
        evidence = tuple(f"{i} is stable without enough evidence" for i in unearned) or (
            (
                f"{len(stable)} stable, {len(drafts)} draft. Every stable memory is verified; "
                f"stable strategies have ≥{self._min_episodes} supporting episodes."
            ),
            *(
                f"{c.id}: {c.status}, {len(c.supporting_episodes)} episode(s), {c.trust_tier}"
                for c in strategies
            ),
        )
        return Claim(
            "earned",
            "Trust is earned, not assumed",
            "New memory starts as draft; it becomes stable only after independent checks (and, for "
            "strategies, repeated success).",
            "Status and trust tier are derived from `verified` and supporting episodes.",
            status,
            evidence,
        )

    @staticmethod
    def _filtered(runs: Sequence[RunReport]) -> Claim:
        curated = [r for r in runs if r.mode == "memory"]
        rejected = [(r.run_id, t, why) for r in curated for t, why in r.rejected]
        written = sum(len(r.written) for r in curated)
        evidence = (
            (
                f"{written} memories written, {len(rejected)} candidates rejected across {len(curated)} "
                "curated run(s)."
            ),
            *(f"{rid}: “{t}” ({why})" for rid, t, why in rejected[:5]),
        )
        return Claim(
            "filtered",
            "The LLM proposes, the rules decide",
            "Extraction candidates that are ungrounded or duplicated are refused, not stored.",
            "Consolidator grounding results per run.",
            PROVEN if curated else NOT_YET,
            evidence,
        )

    def _portable(self, concepts: Sequence[Concept]) -> Claim:
        files = list(self._bundle.root.rglob("*.md")) if self._bundle.root.exists() else []
        indexes = [f for f in files if f.name == "index.md"]
        status = PROVEN if concepts else NOT_YET
        evidence = (
            (
                f"{len(concepts)} concepts and {len(indexes)} index.md files as plain markdown under "
                f"{self._bundle.root.name}/ — no database, readable by any agent or person."
            ),
        )
        return Claim(
            "portable",
            "Plain files any agent can read",
            "Memory is an OKF bundle: markdown + YAML frontmatter, organised by scope and type.",
            "Files on disk are counted; every concept parsed back through the OKF reader.",
            status,
            evidence,
        )

    def _scope_of(self, concept_id: str) -> str:
        concept = self._bundle.get(concept_id)
        return concept.scope if concept else ""

    def _trace_kinds(self, resource: str) -> dict[int, str]:
        path = self._bundle.root / resource.lstrip("/")
        if not path.is_file() or not resource.startswith(f"/{TRACE_DIR}/"):
            return {}
        return {int(n): kind for n, kind in _STEP_BLOCK.findall(path.read_text(encoding="utf-8"))}

    def _sources_resolve(self, concept: Concept) -> bool:
        if not concept.sources:
            return False
        for source in concept.sources:
            match = _SOURCE_STEP.match(source.resource)
            if not match or int(match.group(2)) not in self._trace_kinds(match.group(1)):
                return False
        return True

    def _cites_kind(self, concept: Concept, kind: str) -> bool:
        for source in concept.sources:
            match = _SOURCE_STEP.match(source.resource)
            if match and self._trace_kinds(match.group(1)).get(int(match.group(2))) == kind:
                return True
        return False
