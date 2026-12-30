"""Builds every collaborator once from settings and hands them out as one Services object."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from functools import cache
from typing import TYPE_CHECKING

from langchain_core.language_models import BaseChatModel

from execution_memory.agents.curator import Curator
from execution_memory.agents.engineer import Engineer
from execution_memory.agents.graph import TeamGraph, TeamMembers
from execution_memory.agents.planner import Planner
from execution_memory.agents.reviewer import Reviewer
from execution_memory.agents.state import Task
from execution_memory.config import Settings
from execution_memory.constants import AGENTS_DIR, DATABASE_NAME, REQUESTER_ACTOR
from execution_memory.conversation.data_engineer import DataEngineerSpecialist
from execution_memory.conversation.genie_agent import GenieSpecialist
from execution_memory.conversation.graph import ConversationGraph
from execution_memory.conversation.memory_agent import MemorySpecialist
from execution_memory.conversation.specialist import Specialist
from execution_memory.conversation.store import ConversationStore
from execution_memory.conversation.tasks import InstructionTasks
from execution_memory.demo.history import RunHistory
from execution_memory.demo.runner import DemoRunner
from execution_memory.demo.scenario import build_scenarios
from execution_memory.execution.dashboard import DashboardPublisher
from execution_memory.execution.datasets import dataset_of
from execution_memory.execution.sample_data import (
    RevenueTable,
    finance_revenue,
    generate_orders,
    generate_products,
)
from execution_memory.execution.sandbox import SqlSandbox
from execution_memory.execution.tools import DataEngineeringToolkit
from execution_memory.execution.trace import ExecutionTrace
from execution_memory.integrations.genie_space import GenieSpaceClient
from execution_memory.llm.providers import build_chat_model
from execution_memory.memory.consolidator import Consolidator
from execution_memory.memory.extractor import CandidateExtractor
from execution_memory.memory.retriever import MemoryRetriever
from execution_memory.okf.actors import agent_actor
from execution_memory.okf.bundle import Clock, OkfBundle
from execution_memory.trust.policy import TrustPolicy
from execution_memory.verification.base import Verifier
from execution_memory.verification.genie import GenieRevenueCheck
from execution_memory.verification.process_checks import (
    DashboardLoadTest,
    FinanceReconciliation,
    RowCountCheck,
)

if TYPE_CHECKING:
    from databricks.sdk import WorkspaceClient

logger = logging.getLogger(__name__)

WorkspaceSource = Callable[[], "WorkspaceClient"]


@dataclass(frozen=True)
class Services:
    settings: Settings
    bundle: OkfBundle
    sandbox: SqlSandbox
    policy: TrustPolicy
    team: TeamGraph
    scenarios: Mapping[str, Task]
    history: RunHistory
    conversations: ConversationStore
    clock: Clock
    genie_verifier_enabled: bool
    genie_agent_enabled: bool
    conversation: ConversationGraph | None = None


def utc_now() -> datetime:
    return datetime.now(UTC)


def _workspace_source(settings: Settings) -> WorkspaceSource:
    """Signs in to Databricks once, and only if something (the model or Genie) needs it."""

    @cache
    def workspace() -> WorkspaceClient:
        if not settings.databricks_configured:
            raise ValueError("Databricks is needed (model or Genie) but DATABRICKS_CONFIG_PROFILE is not set")
        from databricks.sdk import WorkspaceClient

        return WorkspaceClient()

    return workspace


def _genie(settings: Settings, workspace: WorkspaceSource, space_id: str) -> GenieSpaceClient:
    return GenieSpaceClient(workspace(), space_id, settings.genie_wait_seconds)


def _verifiers(
    settings: Settings, workspace: WorkspaceSource, sandbox: SqlSandbox, finance: RevenueTable
) -> dict[str, Verifier]:
    verifiers: dict[str, Verifier] = {
        "row-count": RowCountCheck(sandbox),
        "finance": FinanceReconciliation(sandbox, finance),
        "dashboard": DashboardLoadTest(),
    }
    space = settings.genie_verifier_space_id
    if space:
        genie = _genie(settings, workspace, space)
        verifiers["genie"] = GenieRevenueCheck(genie, space, finance, settings.business_utc_offset_hours)
    else:
        logger.info("GENIE_VERIFIER_SPACE_ID is empty; running without the Genie verifier")
    return verifiers


def _sandbox(settings: Settings) -> tuple[SqlSandbox, RevenueTable]:
    offset = settings.business_utc_offset_hours
    orders = generate_orders(settings.sample_order_rows, settings.sample_seed, offset)
    products = generate_products(settings.sample_product_rows, settings.sample_seed)
    datasets = {"orders": dataset_of("orders", orders), "products": dataset_of("products", products)}
    sandbox = SqlSandbox(settings.sandbox_db, datasets, settings.insert_timeout_rows)
    return sandbox, finance_revenue(orders, offset)


def build_bundle(settings: Settings, scenarios: Mapping[str, Task]) -> OkfBundle:
    agent_scope = f"{AGENTS_DIR}/{settings.agent_role}"
    inherits = {project: (agent_scope,) for project in InstructionTasks.projects(scenarios)}
    return OkfBundle(settings.bundle_dir, settings.tenant, inherits, utc_now)


def build_services(settings: Settings) -> Services:
    workspace = _workspace_source(settings)
    model = build_chat_model(settings.llm, workspace)
    scenarios = build_scenarios(settings)
    sandbox, finance = _sandbox(settings)
    dashboard = DashboardPublisher(sandbox, settings.output_dir, settings.dashboard_budget_seconds)
    bundle = build_bundle(settings, scenarios)
    policy = TrustPolicy(settings.strategy_min_episodes)
    author = agent_actor(settings.agent_role, settings.agent_version)

    def toolkit_for(trace: ExecutionTrace, task: Task) -> DataEngineeringToolkit:
        return DataEngineeringToolkit(
            sandbox,
            dashboard,
            task.dashboard,
            trace,
            finance,
            author,
            settings.tool_result_rows,
            settings.business_utc_offset_hours,
        )

    members = TeamMembers(
        retriever=MemoryRetriever(bundle, settings.recall_limit),
        planner=Planner(model),
        engineer=Engineer(model, settings.max_agent_steps),
        reviewer=Reviewer(_verifiers(settings, workspace, sandbox, finance)),
        curator=Curator(
            CandidateExtractor(model, DATABASE_NAME),
            Consolidator(bundle, policy, author, settings.stale_after_days, utc_now),
        ),
    )
    team = TeamGraph(members, toolkit_for, REQUESTER_ACTOR, utc_now)
    core = Services(
        settings=settings,
        bundle=bundle,
        sandbox=sandbox,
        policy=policy,
        team=team,
        scenarios=scenarios,
        history=RunHistory(settings.runs_dir),
        conversations=ConversationStore(settings.conversations_dir),
        clock=utc_now,
        genie_verifier_enabled=bool(settings.genie_verifier_space_id),
        genie_agent_enabled=bool(settings.genie_space_id),
    )
    return replace(core, conversation=_conversation(core, model, workspace))


def _conversation(services: Services, model: BaseChatModel, workspace: WorkspaceSource) -> ConversationGraph:
    """The supervisor and its agents; the data engineer reuses the execution-aware team through the runner."""
    settings = services.settings
    tasks = InstructionTasks(settings.agent_role, settings.dashboard_budget_seconds)
    specialists: list[Specialist] = [
        DataEngineerSpecialist(DemoRunner(services), tasks),
        MemorySpecialist(model, services.bundle, settings.recall_limit),
    ]
    if settings.genie_space_id:
        genie = _genie(settings, workspace, settings.genie_space_id)
        specialists.append(GenieSpecialist(genie, settings.genie_max_rows))
    else:
        logger.info("GENIE_SPACE_ID is empty; the conversation runs without the Genie agent")
    agent_scope = f"{AGENTS_DIR}/{settings.agent_role}"
    return ConversationGraph(
        model=model,
        specialists=specialists,
        retriever=MemoryRetriever(services.bundle, settings.recall_limit),
        tasks=tasks,
        readable_scopes=[*InstructionTasks.projects(services.scenarios), agent_scope],
        store=services.conversations,
        max_calls=settings.chat_max_agent_calls,
        history_turns=settings.chat_history_turns,
        clock=utc_now,
    )
