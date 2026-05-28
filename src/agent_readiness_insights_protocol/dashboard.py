"""Wire models for the live dashboard (SSE events + interactive prompts).

These are the Pydantic shapes shared between:

  - the scanner worker that *emits* SSE events and persists prompts to
    ``<scan_dir>/events.jsonl`` and ``<scan_dir>/prompts.jsonl``;
  - the bundled HTTP server that streams them over
    ``GET /sse/scans/<scan_id>``;
  - the analytics dashboard React app that *consumes* them.

The contract is intentionally small and split out from :mod:`models`
because it represents a different domain — live-scan transport, not the
finding/rule format. Schema is governed by the same
``PROTOCOL_VERSION`` constant so consumers can pin a single dep.

Design notes
------------
- Every event carries a monotonic ``seq`` (per scan_id) so the browser
  can resume via the SSE ``Last-Event-ID`` header. ``seq`` is also the
  index into ``events.jsonl`` after the header line.
- All payloads use ``extra="forbid"`` so unknown fields fail loud at
  parse time on either side of the pipe.
- Prompt payloads, default actions, and answers share the same
  ``type`` discriminator so a malformed payload can't masquerade as the
  wrong prompt kind.
- ``datetime`` fields serialize to ISO-8601 with timezone in JSON
  thanks to Pydantic's default encoder.

See ``agent-readiness-research/docs/superpowers/specs/
2026-05-26-dashboard-mode-design.md`` for the full design (sections
§ 6 SSE schema, § 7 HTTP surface, § 9 prompt model).
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field

from .models import Pillar, Severity

# ---------------------------------------------------------------------------
# Prompt type discriminator
# ---------------------------------------------------------------------------

# Keep as a Literal string union (not Enum) so Pydantic discriminators
# can use it as the discriminator field without StrEnum gymnastics.
PromptType = Literal[
    "classify",
    "members",
    "umbrella",
    "topaction",
    "ratify",
    "clarify",
]


# ---------------------------------------------------------------------------
# Prompt payloads — one per PromptType (sent inside `prompt.requested`)
# ---------------------------------------------------------------------------


class ClassifyOption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    label: str
    confidence: float = Field(ge=0.0, le=1.0)


class ClassifyPromptPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["classify"] = "classify"
    options: list[ClassifyOption]
    allow_freeform: bool = False


class MembersCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    path: str
    detected_type: str  # "single_repo" | "monorepo" | "multi_repo" | "unknown"


class MembersPromptPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["members"] = "members"
    candidates: list[MembersCandidate]
    preselected: list[str] = Field(default_factory=list)


class UmbrellaCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    path: str


class UmbrellaPromptPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["umbrella"] = "umbrella"
    candidates: list[UmbrellaCandidate]
    preselected_id: Optional[str] = None


class TopActionPromptPayload(BaseModel):
    """Mirror of the scanner's top_action block.

    `action` and `verify` are kept as opaque dicts here so the dashboard
    contract doesn't ratchet to every new action kind shipped in
    ``models.py``. The full typed shape lives on the engine side.
    """
    model_config = ConfigDict(extra="forbid")
    type: Literal["topaction"] = "topaction"
    check_id: str
    action: dict
    verify: dict
    fix_hint: Optional[str] = None


class RatifyPromptPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["ratify"] = "ratify"
    finding_id: str
    suggested_action: Literal["accept", "reject", "open_pr", "defer"]
    payload: dict = Field(default_factory=dict)


class ClarifyPromptPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["clarify"] = "clarify"
    question: str
    suggested_answers: list[str] = Field(default_factory=list)
    allow_freeform: bool = True


PromptPayload = Annotated[
    Union[
        ClassifyPromptPayload,
        MembersPromptPayload,
        UmbrellaPromptPayload,
        TopActionPromptPayload,
        RatifyPromptPayload,
        ClarifyPromptPayload,
    ],
    Field(discriminator="type"),
]


# ---------------------------------------------------------------------------
# Prompt answers — same `type` discriminator as payloads
# ---------------------------------------------------------------------------


class ClassifyAnswer(BaseModel):
    """Pick one option or supply a freeform string (if allow_freeform)."""
    model_config = ConfigDict(extra="forbid")
    type: Literal["classify"] = "classify"
    option_id: Optional[str] = None
    freeform: Optional[str] = None


class MembersAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["members"] = "members"
    included: list[str]


class UmbrellaAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["umbrella"] = "umbrella"
    manifest_id: str


class TopActionAnswer(BaseModel):
    """`show_diff` is a non-answering UI affordance; it's NOT a decision."""
    model_config = ConfigDict(extra="forbid")
    type: Literal["topaction"] = "topaction"
    decision: Literal["apply", "skip"]


class RatifyAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["ratify"] = "ratify"
    decision: Literal["accept", "reject", "open_pr", "defer"]


class ClarifyAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["clarify"] = "clarify"
    option_id: Optional[str] = None
    freeform: Optional[str] = None


PromptAnswer = Annotated[
    Union[
        ClassifyAnswer,
        MembersAnswer,
        UmbrellaAnswer,
        TopActionAnswer,
        RatifyAnswer,
        ClarifyAnswer,
    ],
    Field(discriminator="type"),
]


# Default actions have the same shape as answers — they ARE the answer
# the scanner will apply when a prompt expires without user input.
PromptDefaultAction = PromptAnswer


# ---------------------------------------------------------------------------
# SSE event base + lifecycle events
# ---------------------------------------------------------------------------


class _BaseSSEEvent(BaseModel):
    """Common header for every SSE event.

    ``seq`` is monotonic per scan_id; the wire format emits it as the
    SSE ``id:`` line so the browser auto-includes it as
    ``Last-Event-ID`` on reconnect.
    """
    model_config = ConfigDict(extra="forbid")
    seq: int = Field(ge=0)
    at: datetime


class ScanChild(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    path: str


class ScanQueuedEvent(_BaseSSEEvent):
    event: Literal["scan.queued"] = "scan.queued"
    workspace_path: str
    children: list[ScanChild]
    total: int = Field(ge=0)


class ScanStartedEvent(_BaseSSEEvent):
    event: Literal["scan.started"] = "scan.started"
    started_at: datetime


class ScanCompletedEvent(_BaseSSEEvent):
    event: Literal["scan.completed"] = "scan.completed"
    overall_score: float = Field(ge=0.0, le=100.0)
    pillar_scores: dict[str, float]
    top_action: Optional[dict] = None


class ScanExitedEvent(_BaseSSEEvent):
    event: Literal["scan.exited"] = "scan.exited"
    source: Literal["button", "chat", "idle_timeout"]


# ---------------------------------------------------------------------------
# Per-repo events
# ---------------------------------------------------------------------------


class RepoQueuedEvent(_BaseSSEEvent):
    event: Literal["repo.queued"] = "repo.queued"
    repo_id: str


class RepoScanStartedEvent(_BaseSSEEvent):
    event: Literal["repo.scan.started"] = "repo.scan.started"
    repo_id: str
    started_at: datetime


class RepoEvaluatorTickEvent(_BaseSSEEvent):
    """Throttled to ≤ 5/s/repo at the worker."""
    event: Literal["repo.evaluator.tick"] = "repo.evaluator.tick"
    repo_id: str
    evaluator_id: str
    progress_pct: float = Field(ge=0.0, le=100.0)


class RepoFindingSummary(BaseModel):
    """Compact projection of a Finding for the live feed."""
    model_config = ConfigDict(extra="forbid")
    rule_id: str
    pillar: Pillar
    severity: Severity
    message: str


class RepoFindingAddedEvent(_BaseSSEEvent):
    event: Literal["repo.finding.added"] = "repo.finding.added"
    repo_id: str
    finding: RepoFindingSummary


class RepoFindingCounts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    warn: int = Field(default=0, ge=0)
    error: int = Field(default=0, ge=0)
    not_measured: int = Field(default=0, ge=0)


class RepoScanCompletedEvent(_BaseSSEEvent):
    event: Literal["repo.scan.completed"] = "repo.scan.completed"
    repo_id: str
    score: float = Field(ge=0.0, le=100.0)
    pillar_scores: dict[str, float]
    finding_counts: RepoFindingCounts
    completed_at: datetime


class RepoScanFailedEvent(_BaseSSEEvent):
    event: Literal["repo.scan.failed"] = "repo.scan.failed"
    repo_id: str
    error: str


# ---------------------------------------------------------------------------
# Workspace rollup events
# ---------------------------------------------------------------------------


class WorkspaceScoreTickEvent(_BaseSSEEvent):
    """Emitted after each repo.scan.completed; throttled."""
    event: Literal["workspace.score.tick"] = "workspace.score.tick"
    overall_score: float = Field(ge=0.0, le=100.0)
    pillar_scores: dict[str, float]
    delta: float


# ---------------------------------------------------------------------------
# Onboarding wire models (spec 2026-05-27)
#
# Emitted before the scan starts: the enumerator finds nested git repos, the
# classifier suggests a workspace type, the user picks repos in the dashboard
# wizard, and the worker pool launches. Persisted to ``<scan_dir>/onboarding.json``
# so reconfigure can restore the previous selection.
# ---------------------------------------------------------------------------


class RepoCandidate(BaseModel):
    """One candidate repo the enumerator surfaced. Rendered as a card in the
    dashboard's pick-repos step."""
    model_config = ConfigDict(extra="forbid")
    path: str
    name: str
    has_git: bool
    has_readme: bool
    has_pyproject: bool
    has_package_json: bool
    has_agents_md: bool
    size_kb: int = Field(ge=0)
    language_guess: Optional[str] = None
    last_commit: Optional[str] = None  # human-readable, e.g. "2 days ago"


class EnumerationResult(BaseModel):
    """What the git-aware enumerator returns. The flat list `repos` is sorted
    by path (alphabetical) so the dashboard can render deterministically."""
    model_config = ConfigDict(extra="forbid")
    root: str
    root_has_git: bool
    repos: list[RepoCandidate]
    directories_walked: int = Field(ge=0)
    elapsed_ms: int = Field(ge=0)


WorkspaceType = Literal["single_repo", "monorepo", "workspace"]
ClassificationConfidence = Literal["high", "medium", "low"]


class OnboardingClassification(BaseModel):
    """The rule-based classifier's suggestion. The user can override in the
    Detected wizard page via the 'Switch type' link."""
    model_config = ConfigDict(extra="forbid")
    suggested_type: WorkspaceType
    confidence: ClassificationConfidence
    rationale: str  # one-line human-readable explanation


class InspectResult(BaseModel):
    """Return shape of the `inspect(path)` MCP tool and CLI subcommand.

    Composes the raw enumeration with the classifier's suggestion so the
    skill/agent can decide which scan tool (`scan_repo` / `scan_monorepo` /
    `scan_workspace`) to call next in a single round-trip."""
    model_config = ConfigDict(extra="forbid")
    enumeration: EnumerationResult
    classification: OnboardingClassification


class OnboardingSelection(BaseModel):
    """What the user committed in the wizard's Pick repos / Start step.

    `revision` is 1-indexed — incremented each time the user clicks Start
    (initial commit = 1, after reconfigure = 2, etc.). Lets debuggers map
    results back to the config that produced them."""
    model_config = ConfigDict(extra="forbid")
    type: WorkspaceType
    selected_paths: list[str]
    revision: int = Field(ge=1)
    committed_at: datetime


class OnboardingState(BaseModel):
    """On-disk shape of ``<scan_dir>/onboarding.json``.

    Single source of truth for the wizard. Lets a reconnecting browser
    paint the wizard from snapshot and lets Reconfigure restore the
    previous selection."""
    model_config = ConfigDict(extra="forbid")
    scan_id: str
    committed_type: WorkspaceType  # what the user (or tool name) committed
    enumeration: EnumerationResult
    classification: OnboardingClassification
    selection: Optional[OnboardingSelection] = None  # null until first Start
    created_at: datetime


class OnboardingEnumeratedEvent(_BaseSSEEvent):
    """Emitted once when the git-aware enumerator finishes walking root.

    The dashboard's wizard subscribes from `/onboarding/<scan_id>` open;
    this event drives the Detected step's KPI strip and seeds the repo
    cards in the Pick step."""
    event: Literal["onboarding.enumerated"] = "onboarding.enumerated"
    directories_walked: int = Field(ge=0)
    git_repos_found: int = Field(ge=0)
    root_has_git: bool
    repos: list[RepoCandidate]
    elapsed_ms: int = Field(ge=0)


class OnboardingClassifiedEvent(_BaseSSEEvent):
    """Emitted immediately after `OnboardingEnumeratedEvent` once the
    rule-based classifier runs. The dashboard uses this to fill the
    'Suggested classification' card on the Detected page."""
    event: Literal["onboarding.classified"] = "onboarding.classified"
    suggested_type: WorkspaceType
    confidence: ClassificationConfidence
    rationale: str


class OnboardingCommittedEvent(_BaseSSEEvent):
    """Emitted when the user clicks Start in the wizard. The worker pool
    consumes this and begins scanning `selected_paths`. The dashboard
    transitions from /onboarding/<scan_id> to /live/<scan_id>."""
    event: Literal["onboarding.committed"] = "onboarding.committed"
    type: WorkspaceType
    selected_paths: list[str]
    revision: int = Field(ge=1)


class OnboardingReconfiguredEvent(_BaseSSEEvent):
    """Emitted when the user clicks Reconfigure on the live view. The server
    has cancelled all worker subprocesses and deleted live.json + results/*;
    `onboarding.json` is preserved so the wizard can resume from the
    previous selection.

    Browser response: route to /onboarding/<scan_id>, resume at Pick step."""
    event: Literal["onboarding.reconfigured"] = "onboarding.reconfigured"
    previous_revision: int = Field(ge=1)


# ---------------------------------------------------------------------------
# Prompt events
# ---------------------------------------------------------------------------


class PromptRequestedEvent(_BaseSSEEvent):
    event: Literal["prompt.requested"] = "prompt.requested"
    prompt_id: str
    blocking: bool
    payload: PromptPayload
    default_action: PromptDefaultAction


class PromptAnsweredEvent(_BaseSSEEvent):
    event: Literal["prompt.answered"] = "prompt.answered"
    prompt_id: str
    answer: PromptAnswer
    source: Literal["browser", "default"]


class PromptExpiredEvent(_BaseSSEEvent):
    """The scanner applied ``default_action`` because the prompt was not
    answered before ``timeout_s``. The dashboard should mark the prompt
    as ``default_applied`` — the user can still supersede with an answer
    that affects only future evaluators."""
    event: Literal["prompt.expired"] = "prompt.expired"
    prompt_id: str
    default_action: PromptDefaultAction


# ---------------------------------------------------------------------------
# Log line (optional in dashboard)
# ---------------------------------------------------------------------------


class LogLineEvent(_BaseSSEEvent):
    """Throttled to ≤ 5/s/repo. Tailed in the dashboard log panel."""
    event: Literal["log.line"] = "log.line"
    repo_id: Optional[str] = None
    level: Literal["debug", "info", "warn", "error"]
    message: str


# ---------------------------------------------------------------------------
# Tagged union of all SSE events
# ---------------------------------------------------------------------------

SSEEvent = Annotated[
    Union[
        # lifecycle
        ScanQueuedEvent,
        ScanStartedEvent,
        ScanCompletedEvent,
        ScanExitedEvent,
        # per-repo
        RepoQueuedEvent,
        RepoScanStartedEvent,
        RepoEvaluatorTickEvent,
        RepoFindingAddedEvent,
        RepoScanCompletedEvent,
        RepoScanFailedEvent,
        # workspace rollup
        WorkspaceScoreTickEvent,
        # onboarding (plan 1, protocol v0.12.0)
        OnboardingEnumeratedEvent,
        OnboardingClassifiedEvent,
        OnboardingCommittedEvent,
        OnboardingReconfiguredEvent,
        # prompts
        PromptRequestedEvent,
        PromptAnsweredEvent,
        PromptExpiredEvent,
        # log
        LogLineEvent,
    ],
    Field(discriminator="event"),
]


# ---------------------------------------------------------------------------
# Prompt persistence record (matches one line in prompts.jsonl)
# ---------------------------------------------------------------------------


class PromptRecord(BaseModel):
    """One row in ``<scan_dir>/prompts.jsonl``.

    Three event kinds use this same row shape:

      ``requested``       — initial enqueue; ``answer`` is null
      ``answered``        — user clicked a button in the dashboard
      ``expired``         — scanner applied the per-rule default
    """
    model_config = ConfigDict(extra="forbid")
    seq: int = Field(ge=0)
    event: Literal["requested", "answered", "expired"]
    prompt_id: str
    at: datetime
    # populated on `requested` only
    payload: Optional[PromptPayload] = None
    default_action: Optional[PromptDefaultAction] = None
    blocking: Optional[bool] = None
    timeout_s: Optional[int] = Field(default=None, ge=0)
    # populated on `answered` only
    answer: Optional[PromptAnswer] = None
    source: Optional[Literal["browser", "default"]] = None


# ---------------------------------------------------------------------------
# Snapshot endpoint payload (GET /api/scans/<id>/snapshot)
# ---------------------------------------------------------------------------


class WorkspaceScanSnapshot(BaseModel):
    """Materialized state returned by ``GET /api/scans/<scan_id>/snapshot``.

    Lets a client paint without replaying the full ``events.jsonl``.
    The browser then opens SSE from ``last_seq + 1``.
    """
    model_config = ConfigDict(extra="forbid")

    scan_id: str
    last_seq: int = Field(ge=0)
    workspace_path: str
    status: Literal[
        "queued",
        "running",
        "completed",
        "failed",
        "exited",
    ]
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    children: list[ScanChild] = Field(default_factory=list)
    repo_states: dict[str, Literal["queued", "scanning", "completed", "failed"]] = Field(
        default_factory=dict,
    )
    repo_scores: dict[str, float] = Field(default_factory=dict)
    repo_finding_counts: dict[str, RepoFindingCounts] = Field(default_factory=dict)

    overall_score: Optional[float] = None
    pillar_scores: dict[str, float] = Field(default_factory=dict)

    pending_prompts: list[PromptRecord] = Field(default_factory=list)
    default_used_for: list[str] = Field(default_factory=list)

    mode_exit_requested: bool = False
    exit_source: Optional[Literal["button", "chat", "idle_timeout"]] = None
