from __future__ import annotations

from agent_readiness_insights_protocol.models import Pillar


def test_ontology_pillar_exists():
    assert Pillar.ONTOLOGY.value == "ontology"


def test_pillar_enum_values_complete():
    # Lock down the full enum to catch accidental removals.
    values = {p.value for p in Pillar}
    assert values == {"cognitive_load", "feedback", "flow", "safety", "ontology"}
