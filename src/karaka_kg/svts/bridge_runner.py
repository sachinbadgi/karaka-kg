"""Layer 2c: Deterministic Problem Brief -> G_micro -> Audit -> Spec Bridge runner."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

from karaka_kg.schema.models import CitationSpan, ContextPocket, RegisteredNode
from karaka_kg.store.graph_engine import compute_query_coverage_subgraph, evaluate_pratipaksa
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.svts.spec_emitter import emit_svts_specs

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None  # type: ignore[assignment]

_RESERVED_NODE_KEYS = frozenset({"label", "status", "pocket_key", "memory_tier"})
_RESERVED_EDGE_KEYS = frozenset({"src", "dst", "rel_type", "pocket_key", "memory_tier", "salience", "witness_count", "sthala", "kala", "patra"})


def _citation_span(domain: str, payload: Dict[str, Any], tag: str) -> Dict[str, Any]:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return CitationSpan(f"brief:{domain}", digest, tag, 0, len(raw)).__dict__


def _dump_spec(spec: Dict[str, Any]) -> str:
    if yaml is not None:
        return yaml.safe_dump(spec, sort_keys=False, allow_unicode=True)
    return json.dumps(spec, indent=2, ensure_ascii=False)


def _spec_count(spec: Dict[str, Any]) -> int:
    for key in ("nodes", "epochs", "windows", "transitions", "events"):
        if isinstance(spec.get(key), list):
            return len(spec[key])
    return len(spec)


def _ingest_brief(brief: Dict[str, Any]) -> InMemoryGraphStore:
    domain = str(brief.get("domain", "KarakaDomain"))
    sthala, kala, patra = str(brief.get("sthala", "global")), str(brief.get("kala", "contemporary")), str(brief.get("patra", "default"))
    store = InMemoryGraphStore()
    tx = store.begin_tx()

    for idx, ent in enumerate(brief.get("entities", [])):
        eid, elabel = str(ent["id"]), str(ent["label"])
        raw_props = dict(ent.get("properties") or {})
        props = {k: v for k, v in raw_props.items() if k not in _RESERVED_NODE_KEYS}
        if not props.get("citation_span"):
            props["citation_span"] = _citation_span(domain, ent, f"entity:{idx + 1}")
        pocket = ContextPocket(
            str(props.get("sthala", sthala)),
            str(props.get("kala", kala)),
            str(props.get("patra", patra)),
            adhikara=str(props.get("adhikara", "default")),
        )
        node = RegisteredNode(eid, elabel, {"id": eid, "label": elabel, "domain": domain}, props, status="VERIFIED")
        store.upsert_node(tx, node, pocket=pocket, memory_tier=raw_props.get("memory_tier", "PRAMA"))

    for idx, rel in enumerate(brief.get("relations", [])):
        src, dst = str(rel["src"]), str(rel["dst"])
        rel_kala, rel_adhikara = str(rel.get("kala", kala)), str(rel.get("adhikara", "default"))
        pocket = ContextPocket(str(rel.get("sthala", sthala)), rel_kala, str(rel.get("patra", patra)), adhikara=rel_adhikara)
        edge_props = {k: v for k, v in rel.items() if k not in _RESERVED_EDGE_KEYS}
        edge_props.setdefault("polarity", "POSITIVE")
        edge_props.setdefault("pramana_type", "APTA_VAKYA")
        edge_props.setdefault("verification_status", "VERIFIED")
        edge_props.setdefault("sutra_ref", "")
        edge_props.setdefault("citation_span", _citation_span(domain, rel, f"relation:{idx + 1}"))
        edge_props["kala"], edge_props["adhikara"] = rel_kala, rel_adhikara
        store.upsert_edge(tx, str(rel.get("rel_type", "HAS_KARAKA")), src, dst, edge_props, pocket=pocket, memory_tier=rel.get("memory_tier", "PRAMA"))
        if "witness_count" in rel:
            store.graph[src][dst]["witness_count"] = int(rel["witness_count"])
        if "salience" in rel:
            store.graph[src][dst]["salience"] = float(rel["salience"])

    store.commit_tx(tx)
    return store


def _validate_emitted_specs(specs: Dict[str, Dict[str, Any]]) -> None:
    how = specs.get("how") or {}
    what = specs.get("what") or {}
    when = specs.get("when") or {}
    how_nodes = how.get("nodes") or []
    how_ids = {n["id"] for n in how_nodes if isinstance(n, dict) and n.get("id")}
    ep_ids = [n["id"] for n in how_nodes if isinstance(n, dict) and n.get("type") in {"ApiEndpointState", "Endpoint"}]
    errs: List[str] = []
    if not ep_ids:
        errs.append("how spec has no endpoint nodes (add at least one PredicateNode)")
    if not (what.get("nodes") or []) or not (what.get("bindings") or []):
        errs.append("what spec requires non-empty nodes and bindings")
    for b in what.get("bindings") or []:
        if any(t not in how_ids for t in b.get("how_targets") or []):
            errs.append(f"dangling binding target on '{b.get('what_id')}'")
    if not (when.get("epochs") or []) or not (when.get("nodes") or []):
        errs.append("when spec requires non-empty epochs and nodes")
    if errs:
        raise ValueError("Refusing to emit empty/incomplete SVTS specs: " + "; ".join(errs))


def run_vision_to_specs(brief: Dict[str, Any], out_dir: str | Path) -> Dict[str, Any]:
    """Deterministically runs Problem Brief -> G_micro -> Audit -> what/how/when YAML specs."""
    if not isinstance(brief, dict) or not brief.get("entities"):
        raise ValueError("brief must be a dict with at least one entity")
    domain = str(brief.get("domain", "KarakaDomain"))
    store = _ingest_brief(brief)
    graph = store.get_graph()
    seeds: List[str] = list(graph.nodes())
    coverage = compute_query_coverage_subgraph(graph, seeds, min_witness_depth=int(brief.get("min_witness_depth", 1)))
    pratipaksa_failed = [nid for nid in seeds if not evaluate_pratipaksa(graph, nid)["passes_tarka"]]
    specs = emit_svts_specs(graph, domain=domain, lifecycle=brief.get("lifecycle"))
    _validate_emitted_specs(specs)
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    files: Dict[str, str] = {}
    spec_counts: Dict[str, int] = {}
    for name, payload in specs.items():
        out_file = target_dir / f"{name}.yaml"
        out_file.write_text(_dump_spec(payload), encoding="utf-8")
        files[name] = str(out_file)
        spec_counts[name] = _spec_count(payload)
    return {
        "domain": domain,
        "out_dir": str(target_dir),
        "files": files,
        "node_count": graph.number_of_nodes(),
        "edge_count": graph.number_of_edges(),
        "coverage": coverage,
        "pratipaksa_failed": pratipaksa_failed,
        "spec_counts": spec_counts,
    }
