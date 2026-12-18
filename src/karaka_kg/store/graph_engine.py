"""Layer 2b: NetworkX Knowledge Graph Engine ported from graph-harness."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple, Union
import networkx as nx


class CycleDetectedError(ValueError):
    """Raised when an acyclic graph contains cycles."""


def build_kg(nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]], allow_cycles: bool = False) -> nx.DiGraph:
    """Builds an in-memory DiGraph from node and edge dictionaries."""
    g = nx.DiGraph()
    for node in nodes:
        g.add_node(node["id"], **{k: v for k, v in node.items() if k != "id"})
    for edge in edges:
        g.add_edge(
            edge["source"],
            edge["target"],
            **{k: v for k, v in edge.items() if k not in ("source", "target")},
        )
    if not allow_cycles:
        validate_dag(g)
    return g


def validate_dag(g: nx.DiGraph) -> None:
    """Validates that the graph is a Directed Acyclic Graph (DAG)."""
    if not nx.is_directed_acyclic_graph(g):
        cycle = nx.find_cycle(g)
        raise CycleDetectedError(f"Graph contains a cycle: {cycle}")


def diagnose_failure(g: nx.DiGraph, failed_node: str, root_node: str) -> Dict[str, Any]:
    """Min-cut fault isolation for post-failure diagnostics."""
    for u, v in g.edges():
        g[u][v].setdefault("capacity", 1)
    cut_value, (reachable, unreachable) = nx.minimum_cut(g, root_node, failed_node)
    cut_edges = [(u, v) for u in reachable for v in g.successors(u) if v in unreachable]
    return {"cut_value": cut_value, "critical_edges": cut_edges, "isolated_nodes": list(unreachable)}


def verify_liveness(g: nx.DiGraph, terminal_state: Union[str, Sequence[str]]) -> Dict[str, Any]:
    """Proves liveness and absence of dead-end trap states using reachability."""
    targets = [terminal_state] if isinstance(terminal_state, str) else list(terminal_state)
    sink_nodes = [n for n in g.nodes() if g.out_degree(n) == 0 and not g.nodes[n].get("is_terminal")]
    can_reach = set().union(*(nx.ancestors(g, t) | {t} for t in targets if t in g))
    unrecoverable = [n for n in g.nodes() if n not in can_reach]
    return {
        "is_live": len(sink_nodes) == 0 and len(unrecoverable) == 0,
        "sink_nodes": sink_nodes,
        "unrecoverable_states": unrecoverable,
    }


def validate_entity_fsm(states: List[str], transitions: List[Tuple[str, str]], terminal_state: str) -> Dict[str, Any]:
    """Validates state-machine states and transitions via verify_liveness()."""
    state_set = set(states)
    unknown = sorted({s for u, v in transitions for s in (u, v) if s not in state_set})
    g = nx.DiGraph()
    for s in states:
        g.add_node(s, is_terminal=(s == terminal_state))
    g.add_edges_from((u, v) for u, v in transitions if u in state_set and v in state_set)
    live = verify_liveness(g, terminal_state)
    return {**live, "unknown_states": unknown, "is_live": live["is_live"] and not unknown}


def compute_query_coverage_subgraph(
    g: nx.DiGraph,
    seed_nodes: Sequence[str],
    top_k: int = 6,
) -> Dict[str, Any]:
    """Uses Personalized PageRank + Steiner Tree to measure & guarantee connected query coverage."""
    present = [n for n in seed_nodes if n in g]
    if not present:
        return {"is_unified": False, "coverage_ratio": 0.0, "steiner_nodes": [], "pagerank_top": []}
    ug = g.to_undirected()
    pers = {n: (1.0 / len(present) if n in present else 0.0) for n in ug.nodes()}
    pr = nx.algorithms.link_analysis.pagerank_alg._pagerank_python(ug, alpha=0.85, personalization=pers)
    ranked = [n for n, _ in sorted(pr.items(), key=lambda kv: kv[1], reverse=True)[:top_k]]
    comp = nx.node_connected_component(ug, present[0])
    reachable_seeds = [n for n in present if n in comp]
    coverage_ratio = round(len(reachable_seeds) / len(seed_nodes), 4) if seed_nodes else 1.0
    terminals = list(dict.fromkeys([*reachable_seeds, *[n for n in ranked if n in comp]]))
    steiner = nx.algorithms.approximation.steiner_tree(ug.subgraph(comp), terminals) if len(terminals) >= 2 else ug.subgraph(terminals)
    return {
        "is_unified": len(reachable_seeds) == len(seed_nodes),
        "coverage_ratio": coverage_ratio,
        "steiner_nodes": list(steiner.nodes()),
        "steiner_edge_count": steiner.number_of_edges(),
        "pagerank_top": [(n, round(pr[n], 4)) for n in ranked],
    }
