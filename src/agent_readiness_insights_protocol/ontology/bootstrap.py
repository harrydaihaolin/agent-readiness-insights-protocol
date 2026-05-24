"""Typed return value for bootstrap.propose_* tools.

The proposal envelope is what every `bootstrap.propose_*` MCP tool and CLI
verb returns. The skill and downstream consumers parse this; the contract
must be stable.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from agent_readiness_insights_protocol.ontology.types import Lifecycle


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    properties: dict[str, Any]
    lifecycle: Lifecycle


class Ambiguity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    reason: str


class ProposalEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: str
    target_type: str
    proposed: list[Proposal] = Field(default_factory=list)
    unchanged_ratified: list[Proposal] = Field(default_factory=list)
    skipped_already_proposed: list[Proposal] = Field(default_factory=list)
    ambiguities: list[Ambiguity] = Field(default_factory=list)


__all__ = ["Proposal", "Ambiguity", "ProposalEnvelope"]
