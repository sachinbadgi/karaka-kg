"""Layer 2b: Weighted coverage & Pratipakṣa engine reusing karaka_kg.svts_core.graph primitives."""

from __future__ import annotations

from typing import Any, Dict, Sequence
import networkx as nx

from karaka_kg.schema.models import DHARMA_SCOPE_WEIGHT, PRAMANA_WEIGHT, PURUSARTHA_WEIGHT
from karaka_kg.svts_core.graph import (
    CycleDetectedError,
    build_kg,
    diagnose_failure,
    validate_dag,
    validate_entity_fsm,
    verify_dominator_guards,
    verify_liveness,
)

__all__ = [
    "CycleDetectedError",
    "build_kg",
    "compute_query_coverage_subgraph",
    "diagnose_failure",
    "evaluate_pratipaksa",
    "validate_dag",
    "validate_entity_fsm",
    "verify_dominator_guards",
    "verify_liveness",
]


def compute_query_coverage_subgraph(
    g: nx.DiGraph,
    seed_nodes: Sequence[str],
    top_k: int = 6,
    min_witness_depth: int = 1,
) -> Dict[str, Any]:
    """PageRank + Steiner Tree coverage with Bādha vetoes, Yukti weights, and Pramāṇa-bāhulya depth."""
    present = [n for n in seed_nodes if n in g]
    if not present:
        return {"is_unified": False, "coverage_ratio": 0.0, "steiner_nodes": [], "pagerank_top": [], "badha_vetoes": [], "norm_scores": {}, "shallow_edges": [], "meets_depth": False}
    pos_g = nx.DiGraph()
    pos_g.add_nodes_from(g.nodes(data=True))
    badha_vetoes, shallow_edges, samsaya_edges, abhava_edges, vikalpa_edges = [], [], [], [], []
    dharma_blocked: set[str] = set()
    norm_scores: Dict[str, float] = {}
    for u, v, d in g.edges(data=True):
        sal, w_cnt = float(d.get("salience", 1.0)), int(d.get("witness_count", 1))
        scope, pur = str(d.get("dharma_scope", "SVADHARMA")), str(d.get("purusartha", "ARTHA"))
        p_w = PRAMANA_WEIGHT.get(str(d.get("pramana_type", "APTA_VAKYA")), 1.0)
        d_w = DHARMA_SCOPE_WEIGHT.get(scope, 1.0) * PURUSARTHA_WEIGHT.get(pur, 1.0) * p_w
        if d.get("memory_tier") == "SAMSAYA":
            samsaya_edges.append((u, v, str(d.get("role", "SAMSAYA"))))
        if d.get("memory_tier") == "ABHAVA":
            abhava_edges.append((u, v, str(d.get("role", "ANUPALABDHI"))))
        if d.get("memory_tier") == "VIKALPA":
            vikalpa_edges.append((u, v, str(d.get("role", "VIKALPA"))))
        if d.get("polarity") == "INHIBITORY" or sal < 0:
            badha_vetoes.append((u, v, round(abs(sal) * w_cnt * d_w, 4)))
            dharma_blocked.add(v)
            norm_scores[v] = round(norm_scores.get(v, 0.0) - abs(sal) * w_cnt * d_w, 4)
            continue
        if w_cnt < min_witness_depth:
            shallow_edges.append((u, v, w_cnt))
        norm_scores[v] = round(norm_scores.get(v, 0.0) + sal * w_cnt * d_w, 4)
        pos_g.add_edge(u, v, **d)
    for blocked in dharma_blocked:
        norm_scores[blocked] = min(norm_scores.get(blocked, 0.0), 0.0)
        pos_g.remove_edges_from(list(pos_g.in_edges(blocked)))
    ug = pos_g.to_undirected()
    active_seeds = [n for n in present if n not in dharma_blocked]
    if not active_seeds:
        return {"is_unified": False, "coverage_ratio": 0.0, "steiner_nodes": [], "steiner_edge_count": 0, "pagerank_top": [], "badha_vetoes": badha_vetoes, "dharma_blocked": sorted(dharma_blocked), "inhibited_nodes": sorted({v for _, v, _ in badha_vetoes}), "norm_scores": norm_scores, "shallow_edges": shallow_edges, "meets_depth": not shallow_edges, "samsaya_edges": samsaya_edges, "abhava_edges": abhava_edges, "has_abhava_absence": bool(abhava_edges), "has_unresolved_doubt": bool(samsaya_edges or abhava_edges), "vikalpa_edges": vikalpa_edges, "has_vikalpa_ungrounded": bool(vikalpa_edges), "is_complete": False}
    active_total = max(1, len([n for n in seed_nodes if n not in dharma_blocked]))
    pers = {n: (1.0 / len(active_seeds) if n in active_seeds else 0.0) for n in ug.nodes()}
    pr = nx.pagerank(ug, alpha=0.85, personalization=pers)
    ranked = [n for n, _ in sorted(pr.items(), key=lambda kv: kv[1], reverse=True)[:top_k]]
    comp = nx.node_connected_component(ug, active_seeds[0])
    reachable_seeds = [n for n in active_seeds if n in comp]
    coverage_ratio = round(len(reachable_seeds) / active_total, 4) if seed_nodes else 1.0
    terminals = list(dict.fromkeys([*reachable_seeds, *[n for n in ranked if n in comp]]))
    steiner = nx.algorithms.approximation.steiner_tree(ug.subgraph(comp), terminals) if len(terminals) >= 2 else ug.subgraph(terminals)
    return {
        "is_unified": len(reachable_seeds) == active_total,
        "coverage_ratio": coverage_ratio,
        "steiner_nodes": list(steiner.nodes()),
        "steiner_edge_count": steiner.number_of_edges(),
        "pagerank_top": [(n, round(pr[n], 4)) for n in ranked],
        "badha_vetoes": badha_vetoes,
        "dharma_blocked": sorted(dharma_blocked),
        "inhibited_nodes": sorted({v for _, v, _ in badha_vetoes}),
        "norm_scores": norm_scores,
        "shallow_edges": shallow_edges,
        "meets_depth": len(shallow_edges) == 0,
        "samsaya_edges": samsaya_edges,
        "abhava_edges": abhava_edges,
        "has_abhava_absence": len(abhava_edges) > 0,
        "has_unresolved_doubt": len(samsaya_edges) > 0 or len(abhava_edges) > 0,
        "vikalpa_edges": vikalpa_edges,
        "has_vikalpa_ungrounded": len(vikalpa_edges) > 0,
        "is_complete": (len(reachable_seeds) == len(seed_nodes)) and not shallow_edges and not samsaya_edges and not abhava_edges and not vikalpa_edges and not badha_vetoes,
    }


def evaluate_pratipaksa(g: nx.DiGraph, candidate_node_id: str) -> Dict[str, Any]:
    """Counter-claim stress-test (combines YS 2.33 Pratipakṣa-bhāvana and NS 1.1.40 Tarka — distinct classical concepts)."""
    counters = [
        (u, d.get("memory_tier", "PRAMA"), d.get("polarity", "POSITIVE"))
        for u, v, d in g.edges(data=True)
        if v == candidate_node_id and (d.get("polarity") == "INHIBITORY" or d.get("memory_tier") in ("SAMSAYA", "ABHAVA", "VIKALPA"))
    ]
    return {"candidate_id": candidate_node_id, "counter_claims": counters, "counter_claim_count": len(counters), "passes_tarka": len(counters) == 0}
