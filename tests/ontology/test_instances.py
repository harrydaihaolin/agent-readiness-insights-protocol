from __future__ import annotations

from agent_readiness_insights_protocol.ontology.types import (
    InterfaceClaim,
    Lifecycle,
    LifecycleState,
    LinkInstance,
    ObjectInstance,
)


def test_object_instance_proposed_with_markers():
    inst = ObjectInstance(
        apiVersion="agent-readiness.io/v1",
        kind="ObjectInstance",
        metadata={"object_type": "Repo", "id": "agent-readiness-vscode"},
        spec={"properties": {"name": "agent-readiness-vscode", "languages": "???"}},
        lifecycle=Lifecycle(
            state=LifecycleState.PROPOSED,
            proposed_by="bootstrap-mcp",
            proposed_at="2026-05-24T18:42:00Z",
            confidence=0.40,
            markers=["spec.properties.languages"],
        ),
    )
    assert inst.lifecycle.state == LifecycleState.PROPOSED
    assert "spec.properties.languages" in inst.lifecycle.markers


def test_link_instance_carries_from_to_refs():
    li = LinkInstance(
        apiVersion="agent-readiness.io/v1",
        kind="LinkInstance",
        metadata={
            "link_type": "dependsOn",
            "id": "agent-readiness-rules--depends-on--insights-protocol",
        },
        spec={
            "from": {"object_type": "Repo", "id": "agent-readiness-rules"},
            "to": {"object_type": "Repo", "id": "agent-readiness-insights-protocol"},
        },
        lifecycle=Lifecycle(
            state=LifecycleState.RATIFIED,
            proposed_by="bootstrap-mcp",
            proposed_at="2026-05-24T18:42:00Z",
            confidence=1.0,
            markers=[],
            ratified_by="harry",
            ratified_at="2026-05-24T19:00:00Z",
        ),
    )
    assert li.spec["from"]["id"] == "agent-readiness-rules"


def test_interface_claim_satisfaction_states():
    claim = InterfaceClaim(
        interface="Releasable",
        satisfaction="ratified",
        last_checked="2026-05-24T18:45:00Z",
        proof_refs=[".github/workflows/release.yml", "pyproject.toml#project.version"],
    )
    assert claim.satisfaction == "ratified"
