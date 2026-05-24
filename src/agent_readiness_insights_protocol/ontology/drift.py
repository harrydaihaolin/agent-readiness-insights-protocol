"""Typed Drift detection model.

Severity scoring + thresholds per design spec §CI integration.
"""
from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field


class DriftKind(str, Enum):
    REMOVED = "removed"
    RENAMED = "renamed"
    ADDED = "added"
    CHANGED = "changed"


class DriftDelta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: DriftKind
    atom_id: str
    atom_type: str
    new_id: str | None = None
    changed_properties: list[str] = Field(default_factory=list)
    interface_claimed: bool = False


class DriftReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    deltas: list[DriftDelta] = Field(default_factory=list)
    triggering_commit: str | None = None

    @computed_field
    @property
    def severity_score(self) -> int:
        total = 0
        for d in self.deltas:
            if d.kind == DriftKind.REMOVED:
                total += 30 if d.interface_claimed else 15
            elif d.kind == DriftKind.RENAMED:
                total += 20
            elif d.kind == DriftKind.ADDED:
                total += 10
            elif d.kind == DriftKind.CHANGED:
                total += 5 * max(1, len(d.changed_properties))
        return total

    @computed_field
    @property
    def severity_level(self) -> Literal["clean", "warn", "block"]:
        s = self.severity_score
        if s == 0:
            return "clean"
        if s < 70:
            return "warn"
        return "block"
