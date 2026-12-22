"""Bounded loop guard and Tarjan SCC cycle severing restricted strictly to allows_cycle=False G_runtime edges."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
import networkx as nx


def sever_execution_cycles(g: nx.DiGraph) -> List[Tuple[str, str, Dict[str, Any]]]:
    """Severs lowest-(priority, weight) edge in cyclic SCCs ONLY across edges where allows_cycle is False."""
    exec_g = nx.DiGraph()
    exec_g.add_nodes_from(g.nodes(data=True))
    for u, v, d in g.edges(data=True):
        if not d.get("allows_cycle", False):
            exec_g.add_edge(u, v, **d)
    severed: List[Tuple[str, str, Dict[str, Any]]] = []
    while True:
        cyclic = [scc for scc in nx.strongly_connected_components(exec_g) if len(scc) > 1]
        if not cyclic:
            loops = list(nx.nodes_with_selfloops(exec_g))
            if not loops:
                break
            for n in loops:
                data = dict(exec_g[n][n])
                severed.append((n, n, data))
                exec_g.remove_edge(n, n)
                g.remove_edge(n, n)
            continue
        scc = cyclic[0]
        candidates = [(u, v, dict(exec_g[u][v])) for u, v in exec_g.edges() if u in scc and v in scc]
        u, v, data = min(candidates, key=lambda item: (item[2].get("priority", 1), item[2].get("weight", 1.0)))
        severed.append((u, v, data))
        exec_g.remove_edge(u, v)
        g.remove_edge(u, v)
    return severed


def evaluate_bounded_loop(
    g: nx.DiGraph,
    loop_edge: Tuple[str, str],
    current_attempt: int,
    max_attempts: int = 3,
    supervisor_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Enforces k_attempt <= k_max; on breach severs stuck cycle and returns anti-pattern veto record for G_memory."""
    src, dst = loop_edge
    if current_attempt <= max_attempts:
        return {"escalated": False, "severed": [], "anti_patterns": [], "escalation_edge": None}
    severed = sever_execution_cycles(g)
    if g.has_edge(src, dst) and not g[src][dst].get("allows_cycle", False):
        data = dict(g[src][dst])
        severed.append((src, dst, data))
        g.remove_edge(src, dst)
    anti_patterns = [
        {"src": u, "dst": v, "polarity": "INHIBITORY", "reason": f"Bounded loop exceeded (k={current_attempt} > {max_attempts})"}
        for u, v, _ in severed
    ]
    esc = None
    if supervisor_id and supervisor_id in g:
        g.add_edge(src, supervisor_id, priority=100, allows_cycle=False, escalated_from=f"{src}->{dst}")
        esc = (src, supervisor_id)
    return {"escalated": True, "severed": [(u, v) for u, v, _ in severed], "anti_patterns": anti_patterns, "escalation_edge": esc}
