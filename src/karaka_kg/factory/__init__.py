"""Layer 3b₀: Zero-LLM graph-governed multi-agent orchestration (integrated from karaka-factory)."""

from karaka_kg.factory.charter import AnubandhaManifest, CharterError, PanchangaCharter, WorkerSpec, path_in_scope, paths_overlap
from karaka_kg.factory.context_gate import ContextBundle, Escalation, build_worker_context
from karaka_kg.factory.contracts import (
    CodeBuilder, ContractError, DriftWitness, EventSensor, HarnessRegistry,
    VisionProvider, run_dynamic_pipeline, validate_brief_contract, validate_event_contract,
)
from karaka_kg.factory.council import MAX_WORKERS, build_governance_graph, compute_dirty_slice, run_council_wave, validate_council_plan
from karaka_kg.factory.witness import WitnessVerdict, verify_raw_artifacts

__all__ = [
    "MAX_WORKERS", "AnubandhaManifest", "CharterError", "CodeBuilder", "ContextBundle",
    "ContractError", "DriftWitness", "Escalation", "EventSensor", "HarnessRegistry",
    "PanchangaCharter", "VisionProvider", "WitnessVerdict", "WorkerSpec",
    "build_governance_graph", "build_worker_context", "compute_dirty_slice",
    "path_in_scope", "paths_overlap", "run_council_wave", "run_dynamic_pipeline",
    "validate_brief_contract", "validate_council_plan", "validate_event_contract", "verify_raw_artifacts",
]
