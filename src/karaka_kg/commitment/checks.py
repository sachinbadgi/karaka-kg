"""Zero-scipy connectivity and flow conservation checks for G_runtime execution DAGs."""

from __future__ import annotations

import math
import networkx as nx


def check_connectivity(g: nx.DiGraph) -> bool:
    """Replaces scipy/numpy Laplacian Fiedler check with exact O(|V|+|E|) weak connectivity."""
    if g.number_of_nodes() <= 1:
        return True
    return nx.is_connected(g.to_undirected())


def validate_flow_conservation(g: nx.DiGraph, tolerance: float = 1e-6) -> bool:
    """Verifies sum(in_weight) == sum(out_weight) on every intermediate non-isolated vertex."""
    for node_id, data in g.nodes(data=True):
        if data.get("node_type") in ("source", "sink") or data.get("state") == "isolated":
            continue
        in_flow = sum(float(d.get("weight", 1.0)) for _, _, d in g.in_edges(node_id, data=True))
        out_flow = sum(float(d.get("weight", 1.0)) for _, _, d in g.out_edges(node_id, data=True))
        if not math.isclose(in_flow, out_flow, abs_tol=tolerance):
            raise ValueError(f"FLOW_CONSERVATION_VIOLATED at {node_id!r}: in={in_flow} != out={out_flow}")
    return True
