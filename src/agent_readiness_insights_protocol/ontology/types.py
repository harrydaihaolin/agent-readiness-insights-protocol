"""Pydantic models for the five Ontology primitives + lifecycle.

Adapted from Palantir Foundry's Ontology vocabulary:
- ObjectType / LinkType / InterfaceType / FunctionType — direct adoption
- ActionType — atomic single-system mutations
- IntentType — cross-repo flows with append-only ledger (NOT atomic)

Every instance carries a Lifecycle block (proposed | ratified).
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class LifecycleState(str, Enum):
    PROPOSED = "proposed"
    RATIFIED = "ratified"


class Lifecycle(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)
    state: LifecycleState
    proposed_by: str
    proposed_at: str
    confidence: float = Field(ge=0.0, le=1.0)
    markers: list[str] = Field(default_factory=list)
    ratified_by: str | None = None
    ratified_at: str | None = None

    @model_validator(mode="after")
    def ratified_requires_resolved_markers_and_ratifier(self) -> Lifecycle:
        if self.state == LifecycleState.RATIFIED:
            if self.markers:
                raise ValueError(f"Cannot ratify with unresolved markers: {self.markers}")
            if not self.ratified_by or not self.ratified_at:
                raise ValueError("Ratified atoms require ratified_by and ratified_at to be set")
        return self


class _OntologyBase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    apiVersion: Literal["agent-readiness.io/v1"]
    kind: str
    metadata: dict[str, Any]
    spec: dict[str, Any]


class ObjectType(_OntologyBase):
    kind: Literal["ObjectType"]


class LinkType(_OntologyBase):
    kind: Literal["LinkType"]


class InterfaceType(_OntologyBase):
    kind: Literal["InterfaceType"]


class FunctionType(_OntologyBase):
    kind: Literal["FunctionType"]


class ActionType(_OntologyBase):
    kind: Literal["ActionType"]


class IntentType(_OntologyBase):
    kind: Literal["IntentType"]


class ObjectInstance(_OntologyBase):
    kind: Literal["ObjectInstance"]
    lifecycle: Lifecycle


class LinkInstance(_OntologyBase):
    kind: Literal["LinkInstance"]
    lifecycle: Lifecycle


class InterfaceClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    interface: str
    satisfaction: Literal["proposed", "ratified", "pending", "failing"]
    last_checked: str
    reason: str | None = None
    proof_refs: list[str] = Field(default_factory=list)


class IntentStepStatus(str, Enum):
    PENDING = "pending"
    IN_FLIGHT = "in_flight"
    COMMITTED = "committed"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"
    SKIPPED = "skipped"


class IntentLedgerEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent_id: str
    step_id: str
    status: IntentStepStatus
    started_at: str
    ended_at: str | None = None
    observed_world_state_hash: str | None = None
    error_message: str | None = None


__all__ = [
    "ObjectType", "LinkType", "InterfaceType", "FunctionType", "ActionType", "IntentType",
    "ObjectInstance", "LinkInstance", "InterfaceClaim",
    "Lifecycle", "LifecycleState",
    "IntentLedgerEntry", "IntentStepStatus",
]
