from __future__ import annotations

from agent_readiness_insights_protocol.ontology.types import (
    IntentLedgerEntry,
    IntentStepStatus,
)


def test_ledger_entry_pending_to_committed():
    entry = IntentLedgerEntry(
        intent_id="intent-12345",
        step_id="bump_changed",
        status=IntentStepStatus.PENDING,
        started_at="2026-05-24T19:00:00Z",
        ended_at=None,
        observed_world_state_hash="sha256:abc...",
    )
    assert entry.status == IntentStepStatus.PENDING

    entry.status = IntentStepStatus.COMMITTED
    entry.ended_at = "2026-05-24T19:05:00Z"
    assert entry.status == IntentStepStatus.COMMITTED


def test_ledger_step_status_enum_values():
    assert IntentStepStatus.PENDING.value == "pending"
    assert IntentStepStatus.IN_FLIGHT.value == "in_flight"
    assert IntentStepStatus.COMMITTED.value == "committed"
    assert IntentStepStatus.FAILED.value == "failed"
    assert IntentStepStatus.ROLLED_BACK.value == "rolled_back"
    assert IntentStepStatus.SKIPPED.value == "skipped"
