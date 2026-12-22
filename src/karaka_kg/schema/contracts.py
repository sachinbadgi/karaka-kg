"""Layer 1: Shared DRY base contracts and Protocols for self-contained Node and Edge behavior (no global registry)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, FrozenSet, List, Mapping, Optional, Protocol, Tuple, runtime_checkable

from karaka_kg.schema.models import ContextPocket, MemoryTier


@runtime_checkable
class NodeBehavior(Protocol):
    """Contract implemented by any node type owning its admission and FSM state-transition rules."""

    requires_citation: bool
    allowed_states: FrozenSet[str]

    def check_admit(self, node_data: Mapping[str, Any], ctx: Optional[Mapping[str, Any]] = None) -> Tuple[bool, str]: ...
    def can_transition(self, current_state: str, next_state: str) -> Tuple[bool, str]: ...


@runtime_checkable
class EdgeBehavior(Protocol):
    """Contract implemented by any edge type owning write guards, pocket scope, witness merging, decay, and runtime bounds."""

    allows_cycle: bool
    priority: int
    weight: float
    temporal_bound_ms: Optional[int]
    token_capacity: Optional[int]

    def can_write(self, prev_data: Optional[Mapping[str, Any]], new_data: Mapping[str, Any]) -> Tuple[bool, str]: ...
    def applies_to(self, pocket: ContextPocket, edge_pocket_key: str, allowed_keys: FrozenSet[str]) -> bool: ...
    def merge_witness(self, prev_data: Mapping[str, Any], new_data: Mapping[str, Any]) -> Tuple[int, List[str]]: ...
    def decay(self, salience: float, factor: float) -> float: ...


@dataclass(frozen=True)
class BaseNodeContract:
    """Shared base node contract consolidating provenance, admission, and FSM state-transition checks."""

    requires_citation: bool = True
    allowed_states: FrozenSet[str] = field(default_factory=lambda: frozenset({"STAGED", "VERIFIED", "REJECTED"}))
    transitions: Mapping[str, FrozenSet[str]] = field(default_factory=dict)

    def check_admit(self, node_data: Mapping[str, Any], ctx: Optional[Mapping[str, Any]] = None) -> Tuple[bool, str]:
        if self.requires_citation and not node_data.get("citation_span"):
            return False, "PROVENANCE_REQUIRED: missing citation_span"
        return True, "ALLOWED"

    def can_transition(self, current_state: str, next_state: str) -> Tuple[bool, str]:
        if next_state not in self.allowed_states:
            return False, f"INVALID_STATE: {next_state!r} not in allowed_states"
        if self.transitions and next_state not in self.transitions.get(current_state, frozenset()):
            return False, f"INVALID_TRANSITION: {current_state!r} -> {next_state!r}"
        return True, "ALLOWED"


@dataclass(frozen=True)
class BaseEdgeContract:
    """Shared base edge contract consolidating scope matching, witness dedup, decay, and G_runtime edge bounds."""

    polarity: str = "POSITIVE"
    dharma_scope: str = "SVADHARMA"
    memory_tier: MemoryTier = "PRAMA"
    allows_cycle: bool = False
    priority: int = 1
    weight: float = 1.0
    temporal_bound_ms: Optional[int] = None
    token_capacity: Optional[int] = None
    decay_multiplier: float = 1.0

    def can_write(self, prev_data: Optional[Mapping[str, Any]], new_data: Mapping[str, Any]) -> Tuple[bool, str]:
        return True, "ALLOWED"

    def applies_to(self, pocket: ContextPocket, edge_pocket_key: str, allowed_keys: FrozenSet[str]) -> bool:
        return edge_pocket_key in allowed_keys

    def merge_witness(self, prev_data: Mapping[str, Any], new_data: Mapping[str, Any]) -> Tuple[int, List[str]]:
        wids = list(prev_data.get("witness_ids") or [])
        span = new_data.get("citation_span")
        wid = str(span["source_hash"]) if isinstance(span, dict) and span.get("source_hash") else None
        if wid is None:
            return (int(prev_data.get("witness_count", 0)) + 1 if prev_data else 1), wids
        if wid in wids:
            return int(prev_data.get("witness_count", len(wids) or 1)), wids
        wids.append(wid)
        return max(int(prev_data.get("witness_count", 0)) + 1, len(wids)), wids

    def decay(self, salience: float, factor: float) -> float:
        return round(float(salience) * factor * self.decay_multiplier, 4)


@dataclass(frozen=True)
class BadhaEdgeContract(BaseEdgeContract):
    """Immutable Niṣedha/Bādha veto edge: forbids overwriting INHIBITORY with POSITIVE."""

    polarity: str = "INHIBITORY"

    def can_write(self, prev_data: Optional[Mapping[str, Any]], new_data: Mapping[str, Any]) -> Tuple[bool, str]:
        if prev_data and prev_data.get("polarity") == "INHIBITORY" and new_data.get("polarity", "POSITIVE") != "INHIBITORY":
            return False, "BADHA_IMMUTABLE: Immutable Bādha veto — cannot overwrite INHIBITORY with POSITIVE."
        return True, "ALLOWED"


@dataclass(frozen=True)
class MahavrataEdgeContract(BadhaEdgeContract):
    """Yoga Sūtra 2.31 unconditioned universal restraint edge: applies across all pockets, roles, and aliases."""

    dharma_scope: str = "SADHARANA"

    def applies_to(self, pocket: ContextPocket, edge_pocket_key: str, allowed_keys: FrozenSet[str]) -> bool:
        return True


@dataclass(frozen=True)
class AdhikaraNodeContract(BaseNodeContract):
    """Eligibility prerequisite node: requires pre-appointment Upadhā vetting before admission."""

    requires_citation: bool = False

    def check_admit(self, node_data: Mapping[str, Any], ctx: Optional[Mapping[str, Any]] = None) -> Tuple[bool, str]:
        ok, msg = super().check_admit(node_data, ctx)
        if not ok:
            return ok, msg
        if not (ctx or {}).get("upadha_passed", False):
            return False, "UPADHA_REQUIRED: pre-appointment vetting must pass before granting Adhikāra (AS 1.10)."
        return True, "ALLOWED"


def resolve_edge_contract(data: Mapping[str, Any], explicit: Optional[EdgeBehavior] = None) -> EdgeBehavior:
    """Returns explicit EdgeBehavior or selects the matching self-contained contract from edge data (no global registry)."""
    if explicit is not None:
        return explicit
    if data.get("polarity") == "INHIBITORY":
        return MahavrataEdgeContract() if data.get("dharma_scope") == "SADHARANA" else BadhaEdgeContract()
    return BaseEdgeContract(
        polarity=str(data.get("polarity", "POSITIVE")),
        dharma_scope=str(data.get("dharma_scope", "SVADHARMA")),
        memory_tier=data.get("memory_tier", "PRAMA"),  # type: ignore[arg-type]
    )
