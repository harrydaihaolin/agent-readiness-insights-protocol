# tests/ontology/test_bootstrap_envelope.py
from __future__ import annotations

from agent_readiness_insights_protocol.ontology.bootstrap import (
    Ambiguity,
    Proposal,
    ProposalEnvelope,
)
from agent_readiness_insights_protocol.ontology.types import Lifecycle, LifecycleState


def test_envelope_round_trips():
    env = ProposalEnvelope(
        tool="bootstrap.propose_object_instances",
        target_type="Repo",
        proposed=[
            Proposal(
                id="agent-readiness",
                properties={"name": "agent-readiness", "languages": ["python"]},
                lifecycle=Lifecycle(
                    state=LifecycleState.PROPOSED,
                    proposed_by="bootstrap-mcp",
                    proposed_at="2026-05-24T18:42:00Z",
                    confidence=0.95,
                    markers=[],
                ),
            ),
        ],
        unchanged_ratified=[],
        skipped_already_proposed=[],
        ambiguities=[],
    )
    dumped = env.model_dump_json()
    re_loaded = ProposalEnvelope.model_validate_json(dumped)
    assert re_loaded.proposed[0].id == "agent-readiness"
    assert re_loaded.proposed[0].lifecycle.state == LifecycleState.PROPOSED


def test_envelope_ambiguity_carries_reason():
    a = Ambiguity(
        id="agent-readiness-vscode",
        reason="both package.json and pyproject.toml present",
    )
    assert a.reason == "both package.json and pyproject.toml present"


def test_envelope_defaults_are_empty_lists():
    env = ProposalEnvelope(tool="bootstrap.x", target_type="Repo")
    assert env.proposed == []
    assert env.unchanged_ratified == []
    assert env.skipped_already_proposed == []
    assert env.ambiguities == []
