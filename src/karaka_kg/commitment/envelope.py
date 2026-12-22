"""Scoped edge-bound ContextEnvelope with priority-drop token budgeting (protects I_global invariants)."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Sequence, Tuple
from pydantic import BaseModel, Field


class ContextEnvelope(BaseModel):
    """⟨I_global, P_edge, S_local⟩: immutable global invariants, strict edge payload, transient scratchpad."""

    global_invariants: Dict[str, Any] = Field(default_factory=dict)
    edge_payload: Dict[str, Any] = Field(default_factory=dict)
    local_scratchpad: Dict[str, Any] = Field(default_factory=dict)

    @property
    def token_count(self) -> int:
        raw = json.dumps(self.edge_payload, default=str) + json.dumps(self.local_scratchpad, default=str)
        return max(1, len(raw) // 4)

    def create_downstream_envelope(self, new_edge_payload: Optional[Dict[str, Any]] = None) -> "ContextEnvelope":
        """Preserves immutable I_global, forwards edge payload, and resets S_local for stateless vertices."""
        payload = dict(new_edge_payload) if new_edge_payload is not None else dict(self.local_scratchpad or self.edge_payload)
        return ContextEnvelope(global_invariants=dict(self.global_invariants), edge_payload=payload, local_scratchpad={})


def enforce_priority_budget(
    envelope: ContextEnvelope,
    max_tokens: int,
    drop_order: Sequence[str] = (),
) -> Tuple[bool, List[str]]:
    """Drops lowest-priority S_local keys until token_count <= max_tokens. Never mutates global_invariants."""
    if envelope.token_count <= max_tokens:
        return False, []
    dropped: List[str] = []
    candidates = [*[k for k in drop_order if k in envelope.local_scratchpad], *[k for k in list(envelope.local_scratchpad) if k not in drop_order]]
    for key in candidates:
        if envelope.token_count <= max_tokens:
            break
        envelope.local_scratchpad.pop(key, None)
        dropped.append(key)
    if envelope.token_count > max_tokens:
        raise ValueError(f"EDGE_BUDGET_EXCEEDED: payload alone ({envelope.token_count}) > max_tokens ({max_tokens}); I_global untouched.")
    return True, dropped
