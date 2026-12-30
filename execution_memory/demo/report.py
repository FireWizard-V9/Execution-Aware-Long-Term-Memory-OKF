"""Writes run reports, claims and the bundle's contents to the CLI's report logger."""

from __future__ import annotations

from collections.abc import Sequence

from execution_memory.constants import TYPE_FOLDER
from execution_memory.demo.claims import Claim
from execution_memory.demo.records import RunReport
from execution_memory.logging_setup import report_logger
from execution_memory.okf.bundle import OkfBundle

_RULE = "-" * 78


def show_run(report: RunReport) -> None:
    out = report_logger()
    out.info("\n%s\n%s · %s · %s\n%s", _RULE, report.scenario, report.mode, report.run_id, _RULE)
    out.info("Recalled memory : %s", ", ".join(report.recalled) or "none")
    out.info(
        "Tool calls      : %d   failures: %d   decisions recorded: %d",
        report.tool_calls,
        len(report.errors),
        report.decisions,
    )
    for error in report.errors:
        out.info("  failure       : %s", error[:150])
    for check in report.checks:
        out.info(
            "  check         : %-34s %s  %s", check.actor, "PASS" if check.passed else "FAIL", check.detail
        )
    out.info("Episode         : %s", report.episode or "(baseline: memory not written)")
    out.info("Memory written  : %s", ", ".join(report.written) or "none")
    out.info("Strategies used : %s", ", ".join(report.credited) or "none")
    for title, reason in report.rejected:
        out.info("  rejected      : %s (%s)", title, reason)
    out.info("Agent summary   : %s", report.summary.strip()[:400])


def show_comparison(reports: Sequence[RunReport]) -> None:
    out = report_logger()
    out.info("\n%s\nRuns\n%s", _RULE, _RULE)
    out.info("%-18s %-9s %9s %7s %9s %10s", "task", "mode", "recalled", "tools", "failures", "checks ok")
    for r in reports:
        out.info(
            "%-18s %-9s %9d %7d %9d %7d/%d",
            r.scenario,
            r.mode,
            len(r.recalled),
            r.tool_calls,
            len(r.errors),
            r.checks_passed,
            len(r.checks),
        )


def show_claims(claims: Sequence[Claim]) -> None:
    out = report_logger()
    out.info("\n%s\nClaims\n%s", _RULE, _RULE)
    for claim in claims:
        out.info("[%-8s] %s", claim.status, claim.title)
        for line in claim.evidence:
            out.info("           %s", line[:160])


def show_bundle(bundle: OkfBundle) -> None:
    out = report_logger()
    out.info("\n%s\nOKF bundle at %s\n%s", _RULE, bundle.root, _RULE)
    concepts = sorted(bundle.all(), key=lambda c: (c.scope, c.kind, str(c.id)))
    if not concepts:
        out.info("(empty)")
    for c in concepts:
        out.info("%-64s %-8s %s", f"{c.scope}/{TYPE_FOLDER[c.kind]}/{c.id}", c.status, c.trust_tier)
