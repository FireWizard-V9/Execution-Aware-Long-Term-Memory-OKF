"""CLI: python -m execution_memory {serve,demo,run,review,show,reset}."""

from __future__ import annotations

import argparse
import logging
from datetime import UTC, datetime

from execution_memory.agents.observer import LoggingObserver
from execution_memory.config import Settings, load_settings
from execution_memory.demo.claims import ClaimEvaluator
from execution_memory.demo.history import RunHistory
from execution_memory.demo.report import show_bundle, show_claims, show_comparison, show_run
from execution_memory.demo.runner import PROOF_SEQUENCE, DemoRunner, RunRequest
from execution_memory.demo.scenario import REVENUE, build_scenarios
from execution_memory.logging_setup import configure_logging, report_logger
from execution_memory.okf.actors import human_actor
from execution_memory.okf.bundle import OkfBundle
from execution_memory.okf.concept import Verification
from execution_memory.services.container import build_bundle, build_services
from execution_memory.trust.policy import TrustPolicy

logger = logging.getLogger(__name__)


def _bundle(settings: Settings) -> OkfBundle:
    return build_bundle(settings, build_scenarios(settings))


def _serve(settings: Settings, _args: argparse.Namespace) -> None:
    import uvicorn

    from execution_memory.api.app import create_app

    report_logger().info("Execution Memory Lab on http://%s:%d", settings.app_host, settings.app_port)
    uvicorn.run(create_app(build_services(settings)), host=settings.app_host, port=settings.app_port)


def _demo(settings: Settings, _args: argparse.Namespace) -> None:
    services = build_services(settings)
    runner = DemoRunner(services)
    runner.reset()
    reports = runner.run_sequence(PROOF_SEQUENCE, LoggingObserver())
    for report in reports:
        show_run(report)
    show_comparison(reports)
    show_claims(ClaimEvaluator(services.bundle, settings.strategy_min_episodes).evaluate(reports))
    show_bundle(services.bundle)


def _run(settings: Settings, args: argparse.Namespace) -> None:
    services = build_services(settings)
    show_run(DemoRunner(services).run(RunRequest(args.scenario, not args.baseline), LoggingObserver()))
    show_bundle(services.bundle)


def _review(settings: Settings, args: argparse.Namespace) -> None:
    bundle = _bundle(settings)
    concept = bundle.get(args.concept_id)
    if concept is None:
        raise SystemExit(f"No concept {args.concept_id!r} in {bundle.root}")
    policy = TrustPolicy(settings.strategy_min_episodes)
    reviewed = policy.verify(concept, Verification(human_actor(args.reviewer), datetime.now(UTC)))
    path = bundle.save(reviewed)
    report_logger().info("%s is now %s (%s): %s", reviewed.id, reviewed.trust_tier, reviewed.status, path)


def _show(settings: Settings, args: argparse.Namespace) -> None:
    bundle = _bundle(settings)
    if not args.concept_id:
        show_bundle(bundle)
        return
    matches = list(bundle.root.rglob(f"{args.concept_id}.md"))
    if not matches:
        raise SystemExit(f"No concept {args.concept_id!r} in {bundle.root}")
    report_logger().info("%s\n%s", matches[0], matches[0].read_text(encoding="utf-8"))


def _reset(settings: Settings, _args: argparse.Namespace) -> None:
    _bundle(settings).reset()
    RunHistory(settings.runs_dir).clear()
    settings.sandbox_db.unlink(missing_ok=True)
    report_logger().info("Memory bundle, run history and sandbox database removed.")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="execution_memory", description="Execution-aware memory demo")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("serve", help="start the web UI").set_defaults(handler=_serve)
    sub.add_parser("demo", help="clear memory, then run the full proof sequence").set_defaults(handler=_demo)
    run = sub.add_parser("run", help="run one task with the current memory")
    run.add_argument("--scenario", default=REVENUE, help="revenue-dashboard or catalog-dashboard")
    run.add_argument("--baseline", action="store_true", help="run without reading or writing memory")
    run.set_defaults(handler=_run)
    review = sub.add_parser("review", help="record a human review of one concept")
    review.add_argument("concept_id")
    review.add_argument("--reviewer", required=True, help="person id, written as human:<id>")
    review.set_defaults(handler=_review)
    show = sub.add_parser("show", help="list the bundle, or print one concept")
    show.add_argument("concept_id", nargs="?")
    show.set_defaults(handler=_show)
    sub.add_parser("reset", help="delete memory, run history and sandbox").set_defaults(handler=_reset)
    return parser


def main() -> None:
    args = _parser().parse_args()
    settings = load_settings()
    configure_logging(settings.log_level)
    args.handler(settings, args)


if __name__ == "__main__":
    main()
