"""Tests for the live-dashboard wire models (Bundle D, protocol v0.11.0).

Covers:

- Discriminated-union parsing for ``PromptPayload`` / ``PromptAnswer`` /
  ``SSEEvent`` (the three places where a wrong ``type`` / ``event``
  would silently fall through if the discriminator wasn't wired).
- ``extra="forbid"`` on every model — unknown fields reject at load time.
- ``PromptRecord`` round-trips three event kinds with the right
  conditional fields populated.
- ``WorkspaceScanSnapshot`` serializes and rehydrates losslessly.
- Bounds validators (`progress_pct`, `overall_score`, `confidence`).
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import TypeAdapter, ValidationError

from agent_readiness_insights_protocol import (
    ClarifyAnswer,
    ClarifyPromptPayload,
    ClassifyAnswer,
    ClassifyOption,
    ClassifyPromptPayload,
    LogLineEvent,
    MembersAnswer,
    MembersCandidate,
    MembersPromptPayload,
    PromptAnswer,
    PromptAnsweredEvent,
    PromptDefaultAction,
    PromptExpiredEvent,
    PromptPayload,
    PromptRecord,
    PromptRequestedEvent,
    PromptType,
    RatifyAnswer,
    RatifyPromptPayload,
    RepoEvaluatorTickEvent,
    RepoFindingAddedEvent,
    RepoFindingCounts,
    RepoFindingSummary,
    RepoQueuedEvent,
    RepoScanCompletedEvent,
    RepoScanFailedEvent,
    RepoScanStartedEvent,
    ScanChild,
    ScanCompletedEvent,
    ScanExitedEvent,
    ScanQueuedEvent,
    ScanStartedEvent,
    SSEEvent,
    TopActionAnswer,
    TopActionPromptPayload,
    UmbrellaAnswer,
    UmbrellaPromptPayload,
    WorkspaceScanSnapshot,
    WorkspaceScoreTickEvent,
)

# Use a fixed timestamp everywhere so JSON round-trip assertions are stable.
NOW = datetime(2026, 5, 26, 22, 30, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# PromptType — sanity
# ---------------------------------------------------------------------------


def test_prompt_type_literal_is_exactly_six_kinds():
    """Adding/removing a prompt kind is a contract change. Asserting
    the closed set catches accidental drift on either side of the pipe."""
    import typing
    members = set(typing.get_args(PromptType))
    assert members == {
        "classify",
        "members",
        "umbrella",
        "topaction",
        "ratify",
        "clarify",
    }


# ---------------------------------------------------------------------------
# Prompt payload discriminated union
# ---------------------------------------------------------------------------


PromptPayloadAdapter = TypeAdapter(PromptPayload)


@pytest.mark.parametrize(
    "payload_dict,expected_cls",
    [
        (
            {
                "type": "classify",
                "options": [{"id": "a", "label": "A", "confidence": 0.8}],
                "allow_freeform": False,
            },
            ClassifyPromptPayload,
        ),
        (
            {
                "type": "members",
                "candidates": [
                    {
                        "id": "repo-1",
                        "name": "agent-readiness",
                        "path": "/tmp/x",
                        "detected_type": "single_repo",
                    },
                ],
                "preselected": ["repo-1"],
            },
            MembersPromptPayload,
        ),
        (
            {
                "type": "umbrella",
                "candidates": [{"id": "u1", "path": "/x/ontology"}],
                "preselected_id": "u1",
            },
            UmbrellaPromptPayload,
        ),
        (
            {
                "type": "topaction",
                "check_id": "ci.tests_in_workflow",
                "action": {"kind": "create_file", "path": ".github/x.yml"},
                "verify": {"command": "rg .", "description": "x"},
                "fix_hint": "do it",
            },
            TopActionPromptPayload,
        ),
        (
            {
                "type": "ratify",
                "finding_id": "f-001",
                "suggested_action": "accept",
                "payload": {"foo": "bar"},
            },
            RatifyPromptPayload,
        ),
        (
            {
                "type": "clarify",
                "question": "Which monorepo path?",
                "suggested_answers": ["/a", "/b"],
                "allow_freeform": True,
            },
            ClarifyPromptPayload,
        ),
    ],
)
def test_prompt_payload_union_dispatches_on_type(payload_dict, expected_cls):
    parsed = PromptPayloadAdapter.validate_python(payload_dict)
    assert isinstance(parsed, expected_cls)


def test_prompt_payload_unknown_type_rejects():
    with pytest.raises(ValidationError):
        PromptPayloadAdapter.validate_python({"type": "nope", "x": 1})


def test_prompt_payload_extra_field_rejects():
    with pytest.raises(ValidationError):
        PromptPayloadAdapter.validate_python({
            "type": "members",
            "candidates": [],
            "preselected": [],
            "extra_garbage": "no",
        })


def test_classify_option_confidence_bounds():
    with pytest.raises(ValidationError):
        ClassifyOption(id="x", label="X", confidence=1.5)
    with pytest.raises(ValidationError):
        ClassifyOption(id="x", label="X", confidence=-0.1)


# ---------------------------------------------------------------------------
# Prompt answer discriminated union
# ---------------------------------------------------------------------------


PromptAnswerAdapter = TypeAdapter(PromptAnswer)


@pytest.mark.parametrize(
    "answer_dict,expected_cls",
    [
        ({"type": "classify", "option_id": "a"}, ClassifyAnswer),
        ({"type": "members", "included": ["r1", "r2"]}, MembersAnswer),
        ({"type": "umbrella", "manifest_id": "m1"}, UmbrellaAnswer),
        ({"type": "topaction", "decision": "apply"}, TopActionAnswer),
        ({"type": "ratify", "decision": "open_pr"}, RatifyAnswer),
        ({"type": "clarify", "freeform": "blah"}, ClarifyAnswer),
    ],
)
def test_prompt_answer_union_dispatches_on_type(answer_dict, expected_cls):
    parsed = PromptAnswerAdapter.validate_python(answer_dict)
    assert isinstance(parsed, expected_cls)


def test_topaction_decision_rejects_show_diff():
    """`show_diff` is a UI affordance, NOT a terminal decision —
    see § 6.2 and § 7.2 of the design doc."""
    with pytest.raises(ValidationError):
        TopActionAnswer(decision="show_diff")


def test_ratify_decision_rejects_unknown():
    with pytest.raises(ValidationError):
        RatifyAnswer(decision="maybe")


def test_prompt_default_action_is_prompt_answer_alias():
    """Default-action lines on the wire use the same Pydantic shape as
    a user-supplied answer — they ARE the answer the scanner would
    apply if the user never clicked."""
    da: PromptDefaultAction = TopActionAnswer(decision="skip")
    assert da.decision == "skip"


# ---------------------------------------------------------------------------
# SSE event discriminated union — exhaustively cover every event kind
# ---------------------------------------------------------------------------


SSEEventAdapter = TypeAdapter(SSEEvent)


def _ev_kwargs(**overrides):
    kw = {"seq": 1, "at": NOW}
    kw.update(overrides)
    return kw


def test_sse_event_union_dispatches_on_event_field():
    cases = [
        (
            ScanQueuedEvent(
                workspace_path="/x",
                children=[ScanChild(id="r1", name="r1", path="/x/r1")],
                total=1,
                **_ev_kwargs(),
            ),
            "scan.queued",
            ScanQueuedEvent,
        ),
        (
            ScanStartedEvent(started_at=NOW, **_ev_kwargs(seq=2)),
            "scan.started",
            ScanStartedEvent,
        ),
        (
            ScanCompletedEvent(
                overall_score=82.5,
                pillar_scores={"feedback": 70.0},
                top_action={"check_id": "x"},
                **_ev_kwargs(seq=20),
            ),
            "scan.completed",
            ScanCompletedEvent,
        ),
        (
            ScanExitedEvent(source="button", **_ev_kwargs(seq=21)),
            "scan.exited",
            ScanExitedEvent,
        ),
        (
            RepoQueuedEvent(repo_id="r1", **_ev_kwargs(seq=3)),
            "repo.queued",
            RepoQueuedEvent,
        ),
        (
            RepoScanStartedEvent(repo_id="r1", started_at=NOW, **_ev_kwargs(seq=4)),
            "repo.scan.started",
            RepoScanStartedEvent,
        ),
        (
            RepoEvaluatorTickEvent(
                repo_id="r1",
                evaluator_id="ci.x",
                progress_pct=42.0,
                **_ev_kwargs(seq=5),
            ),
            "repo.evaluator.tick",
            RepoEvaluatorTickEvent,
        ),
        (
            RepoFindingAddedEvent(
                repo_id="r1",
                finding=RepoFindingSummary(
                    rule_id="ci.tests_in_workflow",
                    pillar="feedback",
                    severity="warn",
                    message="add tests",
                ),
                **_ev_kwargs(seq=6),
            ),
            "repo.finding.added",
            RepoFindingAddedEvent,
        ),
        (
            RepoScanCompletedEvent(
                repo_id="r1",
                score=89.0,
                pillar_scores={"safety": 92.0},
                finding_counts=RepoFindingCounts(warn=2, error=0, not_measured=1),
                completed_at=NOW,
                **_ev_kwargs(seq=7),
            ),
            "repo.scan.completed",
            RepoScanCompletedEvent,
        ),
        (
            RepoScanFailedEvent(repo_id="r1", error="boom", **_ev_kwargs(seq=8)),
            "repo.scan.failed",
            RepoScanFailedEvent,
        ),
        (
            WorkspaceScoreTickEvent(
                overall_score=80.0,
                pillar_scores={"feedback": 70.0},
                delta=1.5,
                **_ev_kwargs(seq=9),
            ),
            "workspace.score.tick",
            WorkspaceScoreTickEvent,
        ),
        (
            PromptRequestedEvent(
                prompt_id="p-1",
                blocking=True,
                payload=MembersPromptPayload(
                    candidates=[
                        MembersCandidate(
                            id="r1",
                            name="r1",
                            path="/x",
                            detected_type="single_repo",
                        ),
                    ],
                    preselected=["r1"],
                ),
                default_action=MembersAnswer(included=["r1"]),
                **_ev_kwargs(seq=10),
            ),
            "prompt.requested",
            PromptRequestedEvent,
        ),
        (
            PromptAnsweredEvent(
                prompt_id="p-1",
                answer=MembersAnswer(included=["r1", "r2"]),
                source="browser",
                **_ev_kwargs(seq=11),
            ),
            "prompt.answered",
            PromptAnsweredEvent,
        ),
        (
            PromptExpiredEvent(
                prompt_id="p-2",
                default_action=ClassifyAnswer(option_id="a"),
                **_ev_kwargs(seq=12),
            ),
            "prompt.expired",
            PromptExpiredEvent,
        ),
        (
            LogLineEvent(
                repo_id="r1",
                level="info",
                message="loading rules",
                **_ev_kwargs(seq=13),
            ),
            "log.line",
            LogLineEvent,
        ),
    ]

    for ev_obj, expected_event, expected_cls in cases:
        # Round-trip through dict so the discriminator does its job.
        parsed = SSEEventAdapter.validate_python(ev_obj.model_dump(mode="json"))
        assert isinstance(parsed, expected_cls)
        assert parsed.event == expected_event
        assert parsed.seq == ev_obj.seq


def test_sse_event_count_is_exactly_19_kinds():
    """Catches accidental addition / removal of an event class without
    a corresponding spec change. Walks the typing.Union args of the
    annotated discriminated union directly — no Pydantic internals.

    19 = 15 (Bundle D dashboard mode) + 4 (Plan 1 onboarding flow):
    onboarding.{enumerated,classified,committed,reconfigured}.
    """
    import typing

    import agent_readiness_insights_protocol.dashboard as d

    annotated_args = typing.get_args(d.SSEEvent)
    union_type = annotated_args[0]
    leaf_classes = typing.get_args(union_type)
    assert len(leaf_classes) == 19

    # Belt-and-braces: assert the four new onboarding events are present.
    leaf_names = {c.__name__ for c in leaf_classes}
    assert {
        "OnboardingEnumeratedEvent",
        "OnboardingClassifiedEvent",
        "OnboardingCommittedEvent",
        "OnboardingReconfiguredEvent",
    }.issubset(leaf_names)


def test_sse_event_unknown_event_rejects():
    with pytest.raises(ValidationError):
        SSEEventAdapter.validate_python({"seq": 1, "at": NOW, "event": "totally.fake"})


def test_sse_event_extra_field_rejects():
    with pytest.raises(ValidationError):
        SSEEventAdapter.validate_python({
            "seq": 1,
            "at": NOW,
            "event": "repo.queued",
            "repo_id": "r1",
            "rogue_field": True,
        })


def test_progress_pct_bounds():
    with pytest.raises(ValidationError):
        RepoEvaluatorTickEvent(
            repo_id="r1",
            evaluator_id="x",
            progress_pct=101.0,
            **_ev_kwargs(),
        )


def test_overall_score_bounds():
    with pytest.raises(ValidationError):
        ScanCompletedEvent(
            overall_score=120.0,
            pillar_scores={},
            **_ev_kwargs(),
        )


# ---------------------------------------------------------------------------
# PromptRecord — three event kinds with conditional fields
# ---------------------------------------------------------------------------


def test_prompt_record_requested_has_payload_and_default():
    rec = PromptRecord(
        seq=1,
        event="requested",
        prompt_id="p-001",
        at=NOW,
        blocking=True,
        timeout_s=30,
        payload=ClassifyPromptPayload(
            options=[ClassifyOption(id="m", label="monorepo", confidence=0.9)],
        ),
        default_action=ClassifyAnswer(option_id="m"),
    )
    assert rec.event == "requested"
    assert isinstance(rec.payload, ClassifyPromptPayload)
    assert rec.answer is None
    assert rec.source is None


def test_prompt_record_answered_has_answer_and_source():
    rec = PromptRecord(
        seq=2,
        event="answered",
        prompt_id="p-001",
        at=NOW,
        answer=ClassifyAnswer(option_id="m"),
        source="browser",
    )
    assert rec.event == "answered"
    assert rec.payload is None
    assert isinstance(rec.answer, ClassifyAnswer)
    assert rec.source == "browser"


def test_prompt_record_expired_has_default_only():
    rec = PromptRecord(
        seq=3,
        event="expired",
        prompt_id="p-002",
        at=NOW,
        default_action=TopActionAnswer(decision="skip"),
    )
    assert rec.event == "expired"
    assert rec.answer is None
    assert rec.payload is None
    assert isinstance(rec.default_action, TopActionAnswer)


def test_prompt_record_jsonl_roundtrip():
    """One prompts.jsonl line round-trips losslessly."""
    rec = PromptRecord(
        seq=42,
        event="answered",
        prompt_id="p-xyz",
        at=NOW,
        answer=MembersAnswer(included=["r1", "r2"]),
        source="browser",
    )
    line = rec.model_dump_json()
    rec2 = PromptRecord.model_validate_json(line)
    assert rec2 == rec


# ---------------------------------------------------------------------------
# WorkspaceScanSnapshot — paint without replaying
# ---------------------------------------------------------------------------


def test_workspace_scan_snapshot_minimal():
    snap = WorkspaceScanSnapshot(
        scan_id="abc123",
        last_seq=0,
        workspace_path="/x",
        status="queued",
    )
    assert snap.mode_exit_requested is False
    assert snap.children == []
    assert snap.pending_prompts == []


def test_workspace_scan_snapshot_full_roundtrip():
    snap = WorkspaceScanSnapshot(
        scan_id="abc123",
        last_seq=42,
        workspace_path="/x",
        status="running",
        started_at=NOW,
        children=[
            ScanChild(id="r1", name="rules", path="/x/r1"),
            ScanChild(id="r2", name="mcp", path="/x/r2"),
        ],
        repo_states={"r1": "completed", "r2": "scanning"},
        repo_scores={"r1": 89.0},
        repo_finding_counts={
            "r1": RepoFindingCounts(warn=2, error=0, not_measured=1),
        },
        overall_score=82.5,
        pillar_scores={"feedback": 70.0, "safety": 92.0},
        pending_prompts=[
            PromptRecord(
                seq=10,
                event="requested",
                prompt_id="p-1",
                at=NOW,
                blocking=False,
                payload=ClarifyPromptPayload(question="?", suggested_answers=[]),
                default_action=ClarifyAnswer(freeform="no answer"),
            ),
        ],
        default_used_for=["p-old"],
        mode_exit_requested=False,
    )
    blob = snap.model_dump_json()
    rehydrated = WorkspaceScanSnapshot.model_validate_json(blob)
    assert rehydrated == snap


def test_workspace_scan_snapshot_exited_with_source():
    snap = WorkspaceScanSnapshot(
        scan_id="abc",
        last_seq=99,
        workspace_path="/x",
        status="exited",
        mode_exit_requested=True,
        exit_source="button",
    )
    assert snap.exit_source == "button"


def test_workspace_scan_snapshot_extra_field_rejects():
    with pytest.raises(ValidationError):
        WorkspaceScanSnapshot.model_validate({
            "scan_id": "x",
            "last_seq": 0,
            "workspace_path": "/x",
            "status": "queued",
            "rogue": True,
        })


# ---------------------------------------------------------------------------
# Onboarding wire models (spec 2026-05-27)
# ---------------------------------------------------------------------------


def test_repo_candidate_round_trips_and_forbids_extras():
    from agent_readiness_insights_protocol import RepoCandidate

    payload = {
        "path": "mle/projects/llm-eval",
        "name": "llm-eval",
        "has_git": True,
        "has_readme": True,
        "has_pyproject": True,
        "has_package_json": False,
        "has_agents_md": False,
        "language_guess": "Python",
        "size_kb": 4200,
        "last_commit": "2 days ago",
    }
    parsed = RepoCandidate.model_validate(payload)
    assert parsed.path == "mle/projects/llm-eval"
    assert parsed.has_git is True
    assert parsed.size_kb == 4200
    # round-trip
    assert RepoCandidate.model_validate(parsed.model_dump()) == parsed
    # extra="forbid"
    with pytest.raises(ValidationError):
        RepoCandidate.model_validate({**payload, "rogue": 1})


def test_repo_candidate_defaults_for_optional_fields():
    """`last_commit` is optional (a brand-new repo has none); `language_guess` too."""
    from agent_readiness_insights_protocol import RepoCandidate

    minimal = RepoCandidate.model_validate({
        "path": "mle/scratch",
        "name": "scratch",
        "has_git": False,
        "has_readme": False,
        "has_pyproject": False,
        "has_package_json": False,
        "has_agents_md": False,
        "size_kb": 0,
    })
    assert minimal.language_guess is None
    assert minimal.last_commit is None


def test_enumeration_result_round_trips():
    from agent_readiness_insights_protocol import EnumerationResult, RepoCandidate

    cand = RepoCandidate(
        path="mle/projects/llm-eval",
        name="llm-eval",
        has_git=True,
        has_readme=True,
        has_pyproject=True,
        has_package_json=False,
        has_agents_md=False,
        size_kb=4200,
    )
    result = EnumerationResult(
        root="/Users/me/mle",
        root_has_git=False,
        repos=[cand],
        directories_walked=142,
        elapsed_ms=64,
    )
    assert result.repos[0].name == "llm-eval"
    assert EnumerationResult.model_validate(result.model_dump()) == result


def test_enumeration_result_rejects_negative_walk_counts():
    """`directories_walked` and `elapsed_ms` must be non-negative — the
    enumerator can't measure backwards."""
    from agent_readiness_insights_protocol import EnumerationResult

    with pytest.raises(ValidationError):
        EnumerationResult(
            root="/x", root_has_git=False, repos=[], directories_walked=-1, elapsed_ms=0,
        )
    with pytest.raises(ValidationError):
        EnumerationResult(
            root="/x", root_has_git=False, repos=[], directories_walked=0, elapsed_ms=-1,
        )


def test_onboarding_classification_accepts_three_types_only():
    from agent_readiness_insights_protocol import OnboardingClassification

    for t in ("single_repo", "monorepo", "workspace"):
        cls = OnboardingClassification(
            suggested_type=t,
            confidence="medium",
            rationale="Looks like one.",
        )
        assert cls.suggested_type == t

    with pytest.raises(ValidationError):
        OnboardingClassification(
            suggested_type="multi_repo",  # legacy term, not allowed
            confidence="medium",
            rationale="x",
        )


def test_onboarding_classification_confidence_is_closed_set():
    from agent_readiness_insights_protocol import OnboardingClassification

    for c in ("high", "medium", "low"):
        OnboardingClassification(
            suggested_type="workspace",
            confidence=c,
            rationale="x",
        )

    with pytest.raises(ValidationError):
        OnboardingClassification(
            suggested_type="workspace",
            confidence="very_low",
            rationale="x",
        )


def test_inspect_result_composes_enumeration_and_classification():
    from agent_readiness_insights_protocol import (
        EnumerationResult,
        InspectResult,
        OnboardingClassification,
    )

    enum = EnumerationResult(
        root="/Users/me/mle",
        root_has_git=False,
        repos=[],
        directories_walked=142,
        elapsed_ms=64,
    )
    cls = OnboardingClassification(
        suggested_type="workspace",
        confidence="medium",
        rationale="Root has no .git, 7 nested .git.",
    )
    ir = InspectResult(enumeration=enum, classification=cls)
    assert ir.enumeration.elapsed_ms == 64
    assert ir.classification.suggested_type == "workspace"
    # Round-trip preserves both halves.
    assert InspectResult.model_validate(ir.model_dump()) == ir


def test_onboarding_selection_round_trips():
    from agent_readiness_insights_protocol import OnboardingSelection

    sel = OnboardingSelection(
        type="workspace",
        selected_paths=["mle/projects/llm-eval", "mle/projects/data-pipeline"],
        revision=1,
        committed_at=NOW,
    )
    round_tripped = OnboardingSelection.model_validate_json(sel.model_dump_json())
    assert round_tripped == sel
    assert round_tripped.revision == 1


def test_onboarding_selection_revision_starts_at_one():
    """Revisions are 1-indexed — revision 0 has no meaning (no commit yet =
    no OnboardingSelection at all)."""
    from agent_readiness_insights_protocol import OnboardingSelection

    with pytest.raises(ValidationError):
        OnboardingSelection(
            type="workspace",
            selected_paths=[],
            revision=0,
            committed_at=NOW,
        )


def test_onboarding_state_disk_format_round_trips():
    from agent_readiness_insights_protocol import (
        EnumerationResult,
        OnboardingClassification,
        OnboardingSelection,
        OnboardingState,
    )

    state = OnboardingState(
        scan_id="mle-b8e52a",
        committed_type="workspace",
        enumeration=EnumerationResult(
            root="/Users/me/mle",
            root_has_git=False,
            repos=[],
            directories_walked=142,
            elapsed_ms=64,
        ),
        classification=OnboardingClassification(
            suggested_type="workspace",
            confidence="medium",
            rationale="x",
        ),
        selection=OnboardingSelection(
            type="workspace",
            selected_paths=["mle/projects/llm-eval"],
            revision=1,
            committed_at=NOW,
        ),
        created_at=NOW,
    )
    # Disk persistence: dump to JSON, reload exactly.
    blob = state.model_dump_json()
    rehydrated = OnboardingState.model_validate_json(blob)
    assert rehydrated == state


def test_onboarding_state_selection_is_optional_pre_commit():
    """Before the user hits Start, `selection` is None — enumeration and
    classification are still set, but no commit yet."""
    from agent_readiness_insights_protocol import (
        EnumerationResult,
        OnboardingClassification,
        OnboardingState,
    )

    state = OnboardingState(
        scan_id="mle-b8e52a",
        committed_type="workspace",
        enumeration=EnumerationResult(
            root="/Users/me/mle",
            root_has_git=False,
            repos=[],
            directories_walked=142,
            elapsed_ms=64,
        ),
        classification=OnboardingClassification(
            suggested_type="workspace",
            confidence="medium",
            rationale="x",
        ),
        selection=None,
        created_at=NOW,
    )
    assert state.selection is None


def test_onboarding_enumerated_event_round_trips():
    from agent_readiness_insights_protocol import (
        OnboardingEnumeratedEvent,
        RepoCandidate,
    )

    ev = OnboardingEnumeratedEvent(
        seq=1,
        at=NOW,
        directories_walked=142,
        git_repos_found=7,
        root_has_git=False,
        repos=[
            RepoCandidate(
                path="mle/projects/llm-eval",
                name="llm-eval",
                has_git=True,
                has_readme=True,
                has_pyproject=True,
                has_package_json=False,
                has_agents_md=False,
                size_kb=4200,
            ),
        ],
        elapsed_ms=64,
    )
    assert ev.event == "onboarding.enumerated"
    assert ev.git_repos_found == 7
    assert OnboardingEnumeratedEvent.model_validate(ev.model_dump()) == ev


def test_onboarding_enumerated_event_dispatches_through_sseevent_union():
    """The discriminator is the `event` field — must route a raw dict to
    OnboardingEnumeratedEvent without ambiguity."""
    from agent_readiness_insights_protocol import (
        OnboardingEnumeratedEvent,
        SSEEvent,
    )

    adapter = TypeAdapter(SSEEvent)
    parsed = adapter.validate_python({
        "event": "onboarding.enumerated",
        "seq": 1,
        "at": NOW.isoformat(),
        "directories_walked": 142,
        "git_repos_found": 7,
        "root_has_git": False,
        "repos": [],
        "elapsed_ms": 64,
    })
    assert isinstance(parsed, OnboardingEnumeratedEvent)


def test_onboarding_classified_event_round_trips():
    from agent_readiness_insights_protocol import OnboardingClassifiedEvent

    ev = OnboardingClassifiedEvent(
        seq=2,
        at=NOW,
        suggested_type="workspace",
        confidence="medium",
        rationale="Root has no .git, 7 nested .git.",
    )
    assert ev.event == "onboarding.classified"
    assert OnboardingClassifiedEvent.model_validate(ev.model_dump()) == ev


def test_onboarding_classified_event_dispatches_through_sseevent_union():
    from agent_readiness_insights_protocol import (
        OnboardingClassifiedEvent,
        SSEEvent,
    )

    adapter = TypeAdapter(SSEEvent)
    parsed = adapter.validate_python({
        "event": "onboarding.classified",
        "seq": 2,
        "at": NOW.isoformat(),
        "suggested_type": "workspace",
        "confidence": "medium",
        "rationale": "x",
    })
    assert isinstance(parsed, OnboardingClassifiedEvent)


def test_onboarding_committed_event_round_trips():
    from agent_readiness_insights_protocol import OnboardingCommittedEvent

    ev = OnboardingCommittedEvent(
        seq=3,
        at=NOW,
        type="workspace",
        selected_paths=["mle/projects/llm-eval", "mle/projects/data-pipeline"],
        revision=1,
    )
    assert ev.event == "onboarding.committed"
    assert ev.revision == 1
    assert OnboardingCommittedEvent.model_validate(ev.model_dump()) == ev


def test_onboarding_committed_event_rejects_zero_revision():
    """Same invariant as OnboardingSelection — revision is 1-indexed."""
    from agent_readiness_insights_protocol import OnboardingCommittedEvent

    with pytest.raises(ValidationError):
        OnboardingCommittedEvent(
            seq=3,
            at=NOW,
            type="workspace",
            selected_paths=[],
            revision=0,
        )


def test_onboarding_committed_event_dispatches_through_sseevent_union():
    from agent_readiness_insights_protocol import (
        OnboardingCommittedEvent,
        SSEEvent,
    )

    adapter = TypeAdapter(SSEEvent)
    parsed = adapter.validate_python({
        "event": "onboarding.committed",
        "seq": 3,
        "at": NOW.isoformat(),
        "type": "workspace",
        "selected_paths": ["a"],
        "revision": 1,
    })
    assert isinstance(parsed, OnboardingCommittedEvent)


def test_onboarding_reconfigured_event_round_trips():
    from agent_readiness_insights_protocol import OnboardingReconfiguredEvent

    ev = OnboardingReconfiguredEvent(
        seq=99,
        at=NOW,
        previous_revision=1,
    )
    assert ev.event == "onboarding.reconfigured"
    assert ev.previous_revision == 1
    assert OnboardingReconfiguredEvent.model_validate(ev.model_dump()) == ev


def test_onboarding_reconfigured_event_dispatches_through_sseevent_union():
    from agent_readiness_insights_protocol import (
        OnboardingReconfiguredEvent,
        SSEEvent,
    )

    adapter = TypeAdapter(SSEEvent)
    parsed = adapter.validate_python({
        "event": "onboarding.reconfigured",
        "seq": 99,
        "at": NOW.isoformat(),
        "previous_revision": 1,
    })
    assert isinstance(parsed, OnboardingReconfiguredEvent)


def test_package_version_is_0_12_0():
    """Plan 1 of the dashboard-onboarding bundle ships as 0.12.0."""
    import agent_readiness_insights_protocol

    assert agent_readiness_insights_protocol.__version__ == "0.12.0"
