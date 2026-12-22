"""Layer 3b₀: Dynamic black-box plugin contracts and monotone ratchet runner."""
from __future__ import annotations
import hashlib, re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple, runtime_checkable
from karaka_kg.svts.bridge_runner import run_vision_to_specs

class ContractError(ValueError):
    """Raised when a pluggable outer component violates a deterministic core contract."""

@runtime_checkable
class VisionProvider(Protocol):
    def decompose(self, raw_input: Any) -> Dict[str, Any]: ...

@runtime_checkable
class EventSensor(Protocol):
    def sense(self, payload: Any) -> Dict[str, Any]: ...

@runtime_checkable
class CodeBuilder(Protocol):
    def build(self, spec_report: Dict[str, Any]) -> Dict[str, Any]: ...

@runtime_checkable
class DriftWitness(Protocol):
    def verify(self, spec_report: Dict[str, Any], build_report: Dict[str, Any]) -> Dict[str, Any]: ...

_SLOTS: Dict[str, type] = {"vision": VisionProvider, "builder": CodeBuilder, "witness": DriftWitness}

def validate_brief_contract(brief: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(brief, dict) or not brief.get("domain") or not isinstance(brief.get("entities"), list):
        raise ContractError("Vision brief must be a dict with non-empty 'domain' and list 'entities'.")
    return brief

_HEX64 = re.compile(r"^[0-9a-f]{64}$")

def validate_event_contract(event: Dict[str, Any], raw_payload: Any = None) -> Dict[str, Any]:
    h = str(event.get("source_hash", "")) if isinstance(event, dict) else ""
    if not isinstance(event, dict) or any(not event.get(k) for k in ("event_id", "kala", "source_hash", "target_ids")) or not _HEX64.match(h):
        raise ContractError("Event must include event_id, kala, lowercase 64-char hex SHA-256 source_hash, and target_ids.")
    if raw_payload is not None:
        cands = {hashlib.sha256(str(raw_payload).encode("utf-8")).hexdigest()}
        if isinstance(raw_payload, dict) and "text" in raw_payload:
            cands.add(hashlib.sha256(str(raw_payload["text"]).encode("utf-8")).hexdigest())
        if h not in cands:
            raise ContractError("Event source_hash does not match SHA-256 digest of raw_payload.")
    return event

@dataclass
class HarnessRegistry:
    """Registers swappable outer implementations validated deterministically at the core boundary."""
    vision: Optional[VisionProvider] = None
    sensors: Dict[str, EventSensor] = field(default_factory=dict)
    builder: Optional[CodeBuilder] = None
    witness: Optional[DriftWitness] = None
    post_hooks: List[Callable[[Dict[str, Any]], None]] = field(default_factory=list)

    def register(self, slot: str, impl: Any, name: str = "default") -> None:
        if slot == "sensor":
            if not isinstance(impl, EventSensor):
                raise ContractError(f"Sensor {name!r} does not satisfy EventSensor protocol.")
            self.sensors[name] = impl
        elif slot in _SLOTS:
            if not isinstance(impl, _SLOTS[slot]):
                raise ContractError(f"Plugin for {slot!r} does not satisfy {_SLOTS[slot].__name__} protocol.")
            setattr(self, slot, impl)
        else:
            raise ContractError(f"Unknown plugin slot: {slot!r}")

def run_dynamic_pipeline(registry: HarnessRegistry, raw_input: Any, out_dir: str | Path, event_payload: Optional[Tuple[str, Any]] = None) -> Dict[str, Any]:
    """Runs swappable Vision -> (Udbodhaka Event) -> Core Spec Bridge -> Builder -> Sākṣī Witness."""
    brief = validate_brief_contract(registry.vision.decompose(raw_input) if registry.vision else raw_input)
    sensed: Optional[Dict[str, Any]] = None
    if event_payload is not None:
        sname, payload = event_payload
        if sname not in registry.sensors:
            raise ContractError(f"Unregistered sensor: {sname!r}")
        sensed = validate_event_contract(registry.sensors[sname].sense(payload), raw_payload=payload)
        brief = {**brief, "kala": sensed["kala"], "relations": [*brief.get("relations", []), *({**r, "kala": sensed["kala"]} for r in sensed.get("relations", []))]}
    spec_report = run_vision_to_specs(brief, out_dir)
    build_report = registry.builder.build(spec_report) if registry.builder else {"status": "SKIPPED", "green": True}
    witness_report = registry.witness.verify(spec_report, build_report) if registry.witness else {"ok": True, "regressions": 0}
    accepted = bool(witness_report.get("ok", False)) and int(witness_report.get("regressions", 0)) == 0
    result = {"accepted": accepted, "event": sensed, "spec": spec_report, "build": build_report, "witness": witness_report}
    if accepted:
        for hook in registry.post_hooks:
            hook(result)
    return result
