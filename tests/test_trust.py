from __future__ import annotations

import pytest

from execution_memory.okf.concept import Concept, Verification
from execution_memory.okf.ids import ConceptId
from execution_memory.trust.policy import SelfVerificationError, TrustPolicy
from tests.conftest import NOW

AUTHOR = "data-eng-agent/1.0"


def _concept(kind: str = "fact", episodes: tuple[str, ...] = ()) -> Concept:
    return Concept(
        ConceptId.build(kind, "analytics-db", "orders-created-at-utc"),
        "projects/revenue-analytics",
        "t",
        "draft",
        AUTHOR,
        NOW,
        (("Knowledge", "created_at is UTC"),),
        supporting_episodes=episodes,
    )


def test_tiers_follow_verifiers() -> None:
    policy = TrustPolicy(2)
    concept = _concept()
    assert concept.trust_tier == "unverified"
    machine = policy.verify(concept, Verification("process:finance-reconciliation", NOW))
    assert (machine.trust_tier, machine.status) == ("machine-confirmed", "stable")
    human = policy.verify(machine, Verification("human:a.rao", NOW))
    assert human.trust_tier == "human-reviewed"


def test_author_cannot_verify_own_memory_even_with_new_version() -> None:
    with pytest.raises(SelfVerificationError):
        TrustPolicy(2).verify(_concept(), Verification("data-eng-agent/2.0", NOW))


def test_revision_resets_verification() -> None:
    policy = TrustPolicy(2)
    verified = policy.verify(_concept(), Verification("human:a.rao", NOW))
    revised = policy.revise(verified, (("Knowledge", "changed"),), AUTHOR, NOW)
    assert revised.verified == () and revised.status == "draft"


def test_strategy_needs_enough_episodes() -> None:
    policy = TrustPolicy(2)
    one = policy.verify(_concept("strategy", ("ep.a",)), Verification("process:row-count-check", NOW))
    assert one.status == "draft"
    two = policy.verify(_concept("strategy", ("ep.a", "ep.b")), Verification("process:row-count-check", NOW))
    assert two.status == "stable"
