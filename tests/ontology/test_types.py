from __future__ import annotations

import pytest
from pydantic import ValidationError

from agent_readiness_insights_protocol.ontology.types import (
    Lifecycle,
    LifecycleState,
    ObjectType,
)


def test_object_type_minimal_valid():
    ot = ObjectType(
        apiVersion="agent-readiness.io/v1",
        kind="ObjectType",
        metadata={"name": "Repo", "description": "A git repository."},
        spec={
            "identity": {"fields": ["remote_url", "path"], "pk_expression": "{{ remote_url }}#{{ path }}"},
            "properties": [{"name": "name", "type": "string", "required": True}],
        },
    )
    assert ot.metadata["name"] == "Repo"


def test_lifecycle_proposed_to_ratified():
    lc = Lifecycle(
        state=LifecycleState.PROPOSED,
        proposed_by="bootstrap-mcp",
        proposed_at="2026-05-24T18:42:00Z",
        confidence=0.95,
        markers=[],
    )
    assert lc.state == LifecycleState.PROPOSED
    # Set ratifier fields first, THEN promote — order matters with validate_assignment=True
    lc.ratified_by = "harry"
    lc.ratified_at = "2026-05-24T18:50:00Z"
    lc.state = LifecycleState.RATIFIED
    assert lc.state == LifecycleState.RATIFIED


def test_lifecycle_ratified_requires_resolution_of_markers():
    with pytest.raises(ValidationError, match="markers"):
        Lifecycle(
            state=LifecycleState.RATIFIED,
            proposed_by="bootstrap-mcp",
            proposed_at="2026-05-24T18:42:00Z",
            confidence=0.95,
            markers=["properties.languages"],
            ratified_by="harry",
            ratified_at="2026-05-24T18:50:00Z",
        )


def test_lifecycle_ratified_requires_ratifier_fields():
    with pytest.raises(ValidationError, match="ratified_by"):
        Lifecycle(
            state=LifecycleState.RATIFIED,
            proposed_by="bootstrap-mcp",
            proposed_at="2026-05-24T18:42:00Z",
            confidence=0.95,
            markers=[],
        )
