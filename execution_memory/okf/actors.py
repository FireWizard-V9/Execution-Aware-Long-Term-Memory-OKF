"""OKF actor convention and the trust tier derived from verifications."""

from __future__ import annotations

from collections.abc import Iterable

from execution_memory.constants import HUMAN_PREFIX, PROCESS_PREFIX, TIER_HUMAN, TIER_MACHINE, TIER_UNVERIFIED


def agent_actor(role: str, version: str) -> str:
    return f"{role}/{version}"


def human_actor(person_id: str) -> str:
    return f"{HUMAN_PREFIX}{person_id}"


def process_actor(process_id: str) -> str:
    return f"{PROCESS_PREFIX}{process_id}"


def producer(actor: str) -> str:
    """The identity behind an actor, ignoring version: data-eng-agent/2.1 -> data-eng-agent."""
    return actor.split("/", 1)[0]


def is_human(actor: str) -> bool:
    return actor.startswith(HUMAN_PREFIX)


def trust_tier(verifiers: Iterable[str]) -> str:
    actors = list(verifiers)
    if not actors:
        return TIER_UNVERIFIED
    return TIER_HUMAN if any(is_human(a) for a in actors) else TIER_MACHINE
