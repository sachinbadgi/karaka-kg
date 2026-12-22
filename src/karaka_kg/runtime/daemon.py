"""Vaiśeṣika Jīvanayoni event-pulse dispatcher: wakes only the impacted dirty slice (zero polling waste)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, List, Tuple

from karaka_kg.factory.charter import WorkerSpec
from karaka_kg.factory.council import compute_dirty_slice


@dataclass(frozen=True)
class EventPulse:
    """Cryptographic event pulse emitted when an external file, message, or circular changes."""

    event_id: str
    impacted_worker_id: str
    payload_hash: str
    dirty_slice: Tuple[str, ...]


class JivanayoniEventPulse:
    """Pure stdlib event-pulse queue translating triggers into SHA-256 pulses over only affected workers."""

    def __init__(self, workers: List[WorkerSpec]) -> None:
        self._workers = list(workers)
        self.pulses: List[EventPulse] = []

    def emit(self, event_id: str, impacted_worker_id: str, payload: Any) -> EventPulse:
        digest = hashlib.sha256(str(payload).encode("utf-8")).hexdigest()
        dirty = tuple(compute_dirty_slice(self._workers, impacted_worker_id))
        pulse = EventPulse(event_id=event_id, impacted_worker_id=impacted_worker_id, payload_hash=digest, dirty_slice=dirty)
        self.pulses.append(pulse)
        return pulse

    def drain(self) -> List[EventPulse]:
        queued = list(self.pulses)
        self.pulses.clear()
        return queued
