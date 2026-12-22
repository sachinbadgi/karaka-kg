"""L3: Mantri-pariṣad coordinator reusing karaka_kg.svts_core.graph and karaka_kg.factory.contracts."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import networkx as nx

from karaka_kg.factory.charter import CharterError, PanchangaCharter, WorkerSpec, paths_overlap
from karaka_kg.factory.contracts import HarnessRegistry, run_dynamic_pipeline
from karaka_kg.factory.witness import WitnessVerdict, verify_raw_artifacts
from karaka_kg.svts_core.graph import build_kg, validate_dag, verify_dominator_guards

MAX_WORKERS = 4
_GATE_NODE = "__ContextGate__"
_WITNESS_NODE = "__Witness__"


def validate_council_plan(workers: List[WorkerSpec]) -> nx.DiGraph:
    """Enforces Arthaśāstra 1.15.34 secret-counsel bound (<=4; 1.15.41: yathāsāmarthyam), disjoint owned_paths, and acyclic DAG."""
    if len(workers) > MAX_WORKERS:
        raise CharterError(f"MAX_WORKERS exceeded: {len(workers)} > {MAX_WORKERS} (Arthaśāstra 1.15.34 secret-counsel bound).")
    ids = {w.worker_id for w in workers}
    for w in workers:
        unknown = [dep for dep in w.depends_on if dep not in ids]
        if unknown:
            raise CharterError(f"Worker {w.worker_id!r} references unknown depends_on: {unknown}.")
    for i, w in enumerate(workers):
        for other in workers[i + 1 :]:
            if any(paths_overlap(pa, pb) for pa in w.owned_paths for pb in other.owned_paths):
                raise CharterError(f"owned_paths overlap between {w.worker_id!r} and {other.worker_id!r}.")
    nodes = [{"id": w.worker_id} for w in workers]
    edges = [{"source": dep, "target": w.worker_id} for w in workers for dep in w.depends_on]
    g = build_kg(nodes, edges, allow_cycles=True)
    validate_dag(g)
    return g


def build_governance_graph(workers: List[WorkerSpec]) -> Dict[str, Any]:
    """Wraps workers between ContextGate and Witness and proves zero bypass via Lengauer-Tarjan dominators."""
    dag = validate_council_plan(workers)
    order = list(nx.topological_sort(dag))
    w_ids = [w.worker_id for w in workers]
    nodes = [{"id": _GATE_NODE}, {"id": _WITNESS_NODE}, *[{"id": wid} for wid in w_ids]]
    edges = [
        *[{"source": _GATE_NODE, "target": wid} for wid in w_ids if dag.in_degree(wid) == 0],
        *[{"source": u, "target": v} for u, v in dag.edges()],
        *[{"source": wid, "target": _WITNESS_NODE} for wid in w_ids if dag.out_degree(wid) == 0],
    ]
    gov = build_kg(nodes, edges, allow_cycles=False)
    dom = verify_dominator_guards(gov, _GATE_NODE, [_GATE_NODE], [*w_ids, _WITNESS_NODE])
    post = verify_dominator_guards(gov.reverse(), _WITNESS_NODE, [_WITNESS_NODE], [*w_ids, _GATE_NODE])
    return {"order": order, "is_guarded": bool(dom["is_guarded"] and post["is_guarded"]), "unguarded": [*dom["unguarded"], *post["unguarded"]], "graph": gov}


def compute_dirty_slice(workers: List[WorkerSpec], impacted_worker_id: str) -> List[str]:
    """Udbodhaka / Āpad-dharma blast radius: returns only the impacted worker and downstream dependents."""
    dag = validate_council_plan(workers)
    if impacted_worker_id not in dag:
        return []
    dirty = {impacted_worker_id, *nx.descendants(dag, impacted_worker_id)}
    return [wid for wid in nx.topological_sort(dag) if wid in dirty]


def run_council_wave(
    charter: PanchangaCharter,
    workers: List[WorkerSpec],
    registry: HarnessRegistry,
    raw_brief: Dict[str, Any],
    out_dir: str | Path,
    event_payload: Optional[Tuple[str, Any]] = None,
) -> Dict[str, Any]:
    """Executes one governed wave: validate charter/DAG/dominators -> dynamic pipeline -> independent Witness."""
    gov = build_governance_graph(workers)
    if not gov["is_guarded"]:
        raise CharterError(f"Governance bypass detected: {gov['unguarded']}")
    pipeline = run_dynamic_pipeline(registry, raw_brief, out_dir, event_payload=event_payload)
    verdict: WitnessVerdict = verify_raw_artifacts(
        spec_dir=out_dir,
        regressions=int(pipeline["witness"].get("regressions", 0)),
    )
    return {
        "wave_id": charter.wave_id,
        "accepted": bool(pipeline["accepted"]) and verdict.accepted,
        "governance": {k: v for k, v in gov.items() if k != "graph"},
        "pipeline": pipeline,
        "witness": verdict,
    }
