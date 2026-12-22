"""Mīmāṁsā Apūrva / Karmāśaya deferred async outcome ledger closing Pravṛtti → Apūrva → Saṁskāra."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional

from karaka_kg.store.graph_store import InMemoryGraphStore

OutcomeStatus = Literal["PENDING", "VERIFIED", "FAILED"]


@dataclass
class ApurvaRecord:
    """Deferred real-world action effect awaiting external confirmation."""

    action_id: str
    src_id: str
    dst_id: str
    due_at: float
    status: OutcomeStatus = "PENDING"
    detail: Dict[str, Any] = field(default_factory=dict)


class ApurvaLedger:
    """Tracks pending real-world outcomes and feeds settled verdicts back into Saṁskāra salience."""

    def __init__(self) -> None:
        self._records: Dict[str, ApurvaRecord] = {}

    def register_pending(self, action_id: str, src_id: str, dst_id: str, ttl_seconds: float = 3600.0, detail: Optional[Dict[str, Any]] = None) -> ApurvaRecord:
        rec = ApurvaRecord(action_id=action_id, src_id=src_id, dst_id=dst_id, due_at=time.time() + ttl_seconds, detail=dict(detail or {}))
        self._records[action_id] = rec
        return rec

    def settle_outcome(self, action_id: str, succeeded: bool, store: Optional[InMemoryGraphStore] = None, delta: float = 0.5) -> ApurvaRecord:
        rec = self._records[action_id]
        rec.status = "VERIFIED" if succeeded else "FAILED"
        if store is not None and store.graph.has_edge(rec.src_id, rec.dst_id):
            tx = store.begin_tx()
            store.reinforce_samskara(tx, rec.src_id, rec.dst_id, delta=(delta if succeeded else -delta))
            store.commit_tx(tx)
        return rec

    def overdue(self, now: Optional[float] = None) -> List[ApurvaRecord]:
        ts = time.time() if now is None else now
        return [r for r in self._records.values() if r.status == "PENDING" and r.due_at <= ts]
