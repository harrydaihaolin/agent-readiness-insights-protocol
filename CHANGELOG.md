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
