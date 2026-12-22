"""L2a: mantra-gupti (minimal Steiner slice, Arthaśāstra) and rāja-nivedana (sovereign escalation gate)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Set, Tuple

from karaka_kg.factory.charter import WorkerSpec, path_in_scope
from karaka_kg.store.graph_engine import compute_query_coverage_subgraph
from karaka_kg.store.graph_store import InMemoryGraphStore


@dataclass(frozen=True)
class Escalation:
    """Structured rāja-nivedana escalation emitted when a worker hits ambiguity, veto, or scope boundary."""

    worker_id: str
    kind: str
    reason: str
    evidence: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ContextBundle:
    """Minimal isolated context slice granted to a single Adhyakṣa worker (prevents mantra-bheda)."""

    worker_id: str
    nodes: Set[str]
    edges: List[Tuple[str, str, Dict[str, Any]]]
    coverage: Dict[str, Any]
    escalations: List[Escalation]


def build_worker_context(
    store: InMemoryGraphStore,
    worker: WorkerSpec,
    requested_paths: Tuple[str, ...] = (),
    min_witness_depth: int = 1,
) -> ContextBundle:
    """Builds a pocket-isolated Steiner subgraph slice (mantra-gupti) and raises rāja-nivedana escalations."""
    escalations: List[Escalation] = [
        Escalation(worker.worker_id, "OUT_OF_SCOPE", f"Path {p!r} outside owned_paths {worker.owned_paths}", {"path": p})
        for p in requested_paths
        if not path_in_scope(p, worker.owned_paths)
    ]
    sub = store.query_pocket(worker.pocket) if worker.pocket is not None else store.get_graph()
    seeds = list(worker.seed_nodes) if worker.seed_nodes else list(sub.nodes())
    cov = compute_query_coverage_subgraph(sub, seeds, min_witness_depth=min_witness_depth) if seeds else {"is_complete": True, "steiner_nodes": [], "badha_vetoes": [], "samsaya_edges": []}
    allowed_nodes = set(cov.get("steiner_nodes") or []) | {s for s in seeds if s in sub}
    edges = [(u, v, dict(d)) for u, v, d in sub.edges(data=True) if u in allowed_nodes and v in allowed_nodes]

    if cov.get("samsaya_edges"):
        escalations.append(Escalation(worker.worker_id, "SAMSAYA", "Unresolved doubt edges require Rājā decision.", {"edges": cov["samsaya_edges"]}))
    if cov.get("badha_vetoes"):
        escalations.append(Escalation(worker.worker_id, "BADHA", "Inhibitory veto detected in worker slice.", {"vetoes": cov["badha_vetoes"]}))
    return ContextBundle(worker.worker_id, allowed_nodes, edges, cov, escalations)


def build_appeal_chain(worker_id: str, pocket: Any, kind: str, reason: str) -> List[Escalation]:
    """Yājñ. 2.30 upward appellate escalation chain: Kula → Śreṇī → Pūga → Rāṣṭra."""
    path = pocket.appeal_path() if hasattr(pocket, "appeal_path") else [str(pocket)]
    return [Escalation(worker_id, kind, reason, {"forum_level": idx, "pocket_key": pk}) for idx, pk in enumerate(path)]
