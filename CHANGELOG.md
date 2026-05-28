## 0.12.0 (2026-05-27)

### Added
- New onboarding wire models on the `dashboard` module (Plan 1 of the
  dashboard-onboarding bundle):
  - **`RepoCandidate`** — single candidate directory the git-aware
    enumerator surfaced. Rendered as a card in the dashboard's pick-repos
    wizard step.
  - **`EnumerationResult`** — flat list of `RepoCandidate` + walk metadata
    (`root_has_git`, `directories_walked`, `elapsed_ms`). Response shape
    of the new scanner-side `enumerate_git_repos()` function.
  - **`OnboardingClassification`** — what the rule-based classifier
    suggests: `suggested_type` (workspace / monorepo / single_repo),
    `confidence` (high / medium / low), `rationale` (one-line string).
    Two new `Literal` aliases: `WorkspaceType` and
    `ClassificationConfidence`.
  - **`InspectResult`** — composes `EnumerationResult` + classification.
    Return shape of the new `inspect(path)` MCP tool and
    `agent-readiness inspect` CLI subcommand.
  - **`OnboardingSelection`** — what the user committed in the wizard:
    `type`, `selected_paths`, `revision` (1-indexed), `committed_at`.
  - **`OnboardingState`** — on-disk shape of
    `<scan_dir>/onboarding.json`. Composes enumeration, classification,
    optional selection (null pre-commit), and `created_at`.
- **4 new SSE event types** added to the `SSEEvent` discriminated union:
  - `onboarding.enumerated` — emitted once when the enumerator finishes
    walking root. Carries the candidate list and walk counts.
  - `onboarding.classified` — emitted immediately after, with the
    classifier's suggestion.
  - `onboarding.committed` — emitted when the user clicks Start in the
    wizard. Triggers the worker pool.
  - `onboarding.reconfigured` — emitted when the user hits Reconfigure
    on the live page; tells the browser to route back to the wizard.
- SSE event count guard updated 15 → 19.
- See `agent-readiness-research/docs/superpowers/specs/
  2026-05-27-dashboard-onboarding-design.md` for the full design (§ 6.1
  InspectResult, § 6.2 enumeration & classification, § 6.8 SSE events).

### Migration
- Purely additive — no existing model changed. `PROTOCOL_VERSION` stays
  at 2. Consumers can pin to `>=0.12.0,<0.13.0` to opt into the
  onboarding wire models.

## 0.11.0 (2026-05-26)

### Added
- New `dashboard` module shipping the wire models for the live dashboard
  (Bundle D, agent-readiness scan-and-view SSE):
  - **15 SSE event types** as a discriminated union on the ``event``
    field: lifecycle (``scan.queued``, ``scan.started``,
    ``scan.completed``, ``scan.exited``), per-repo (``repo.queued``,
    ``repo.scan.started``, ``repo.evaluator.tick``,
    ``repo.finding.added``, ``repo.scan.completed``,
    ``repo.scan.failed``), workspace rollup
    (``workspace.score.tick``), prompts (``prompt.requested``,
    ``prompt.answered``, ``prompt.expired``), and the optional
    ``log.line`` tail. Re-exported as ``SSEEvent``.
  - **6 prompt payload types** as a discriminated union on the
    ``type`` field: ``ClassifyPromptPayload``,
    ``MembersPromptPayload``, ``UmbrellaPromptPayload``,
    ``TopActionPromptPayload``, ``RatifyPromptPayload``,
    ``ClarifyPromptPayload``. Re-exported as ``PromptPayload``.
  - **6 matching prompt answer types** (``ClassifyAnswer``, ...,
    ``ClarifyAnswer``) re-exported as ``PromptAnswer``;
    ``PromptDefaultAction`` is an alias since the scanner's
    per-rule fallback IS the answer it would apply on its own.
  - ``PromptRecord`` (one line of ``<scan_dir>/prompts.jsonl``,
    three event kinds — ``requested`` / ``answered`` / ``expired``).
  - ``WorkspaceScanSnapshot`` (response shape for
    ``GET /api/scans/<id>/snapshot`` — lets a reconnecting browser
    paint without replaying the full ``events.jsonl``).
- See ``agent-readiness-research/docs/superpowers/specs/
  2026-05-26-dashboard-mode-design.md`` for the full design (§ 6 SSE
  schema, § 7 HTTP surface, § 9 prompt model).

### Migration
- Purely additive — no existing model changed. Consumers can pin to
  ``>=0.11.0,<0.12.0`` to opt into the dashboard types.

## 0.10.0 (2026-05-26)

### Added
- `Rule.namespace` literal widened from `Literal["schema", "validation"]` to
  `Literal["schema", "validation", "inference"]`. The new ``inference`` value
  registers ontology-pillar rules whose findings are derived facts from the
  workspace ontology graph (matched by the engine's ``ontology_inference``
  private matcher and the ``agent_readiness.ontology.reasoning`` forward
  chainer that ship in agent-readiness v3.3.0) rather than direct file
  scans. See ``docs/superpowers/plans/2026-05-26-bundle-c-ontology-reasoning.md``
  in ``agent-readiness-research`` for the rollout plan.

### Migration
- Backwards-compatible literal widening; rules using ``schema`` / ``validation``
  / unset continue to validate unchanged. Consumers with exhaustive matches
  on the previous literal should add an ``inference`` arm.
- Re-pin to ``>=0.10.0,<0.11.0`` to opt into the ``inference`` value.

## 0.8.0 (2026-05-24)

### Added
- Proposal envelope contract: `Proposal`, `Ambiguity`, `ProposalEnvelope`.

### Included since 0.7.0 (M0 milestone)
- Ontology primitives: `ObjectType`, `LinkType`, `InterfaceType`, `FunctionType`, `ActionType`, `IntentType`.
- Ontology instances: `ObjectInstance`, `LinkInstance`, `InterfaceClaim`.
- Lifecycle model: `Lifecycle`, `LifecycleState` (proposed / ratified).
- Intent ledger: `IntentLedgerEntry`, `IntentStepStatus`.
- `Pillar.ONTOLOGY` enum value.

### Deprecated
- `pillar_scores.coordination` JSON field replaced by `pillar_scores.ontology`.
  Scanner emits both during the deprecation window (M5 → M6). The legacy
  field will be removed in v1.0.

### Migration
- Re-pin to `>=0.8.0,<0.9.0` to opt into the proposal envelope types.
- Consumers can keep reading `pillar_scores.coordination`; it is aliased from
  `pillar_scores.ontology` by the scanner's M3.6 aggregator.

## 0.7.0 (2026-05-24)

Initial ontology pillar types: five primitives, instances, lifecycle, intent
ledger, and `Pillar.ONTOLOGY`.
