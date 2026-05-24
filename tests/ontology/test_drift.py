"""Tests for drift severity scoring + level thresholds."""
from __future__ import annotations

from agent_readiness_insights_protocol.ontology.drift import (
    DriftDelta,
    DriftKind,
    DriftReport,
)


def test_empty_report_is_clean():
    assert DriftReport().severity_level == "clean"
    assert DriftReport().severity_score == 0


def test_severity_warn_threshold():
    report = DriftReport(deltas=[
        DriftDelta(kind=DriftKind.REMOVED, atom_id="r1", atom_type="Repo", interface_claimed=True),  # 30
        DriftDelta(kind=DriftKind.ADDED, atom_id="r2", atom_type="Repo"),  # 10
        DriftDelta(
            kind=DriftKind.CHANGED,
            atom_id="r3",
            atom_type="Repo",
            changed_properties=["languages", "primary_manifest"],
        ),  # 10
    ])
    assert report.severity_score == 50
    assert report.severity_level == "warn"


def test_severity_block_threshold():
    report = DriftReport(deltas=[
        DriftDelta(kind=DriftKind.RENAMED, atom_id=str(i), atom_type="Repo", new_id=f"new-{i}")
        for i in range(4)
    ])  # 4 × 20 = 80
    assert report.severity_score == 80
    assert report.severity_level == "block"


def test_changed_with_no_properties_still_scores():
    # CHANGED with empty properties still scores 5*max(1,0)=5
    report = DriftReport(deltas=[
        DriftDelta(kind=DriftKind.CHANGED, atom_id="r", atom_type="Repo"),
    ])
    assert report.severity_score == 5
