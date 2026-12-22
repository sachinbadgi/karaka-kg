"""Layer 2c: Symbolically Verifiable Topology Synthesis (SVTS) over G_macro and G_micro."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Protocol, Set, Tuple
import networkx as nx


@dataclass
class SVTSTask:
    """Symbolically verifiable multi-hop reasoning task synthesized from G_macro + G_micro."""

    task_id: str
    query: str
    seed_node_id: str
    gold_path: List[Tuple[str, str, str]]
    target_node_ids: Set[str]
    gold_citations: List[Dict[str, Any]]
    hop_count: int


class MacroGraphOracle(Protocol):
    def is_valid_edge_type(self, src_label: str, rel_type: str, dst_label: str) -> bool: ...
    def allowed_outgoing_relations(self, src_label: str) -> List[str]: ...


class MicroGraphReader(Protocol):
    def get_node_label(self, node_id: str) -> str: ...
    def get_outgoing_edges(self, node_id: str, rel_type: str) -> List[Dict[str, Any]]: ...
    def sample_seed_nodes(self, limit: int) -> List[str]: ...


class NetworkXMicroReader:
    """MicroGraphReader adapter over an in-memory networkx.DiGraph."""

    def __init__(self, graph: nx.DiGraph) -> None:
        self._g = graph

    def get_node_label(self, node_id: str) -> str:
        return str(self._g.nodes[node_id].get("label", ""))

    def get_outgoing_edges(self, node_id: str, rel_type: str) -> List[Dict[str, Any]]:
        edges = [
            {"target_id": dst, **data}
            for _, dst, data in self._g.out_edges(node_id, data=True)
            if data.get("rel_type") == rel_type
        ]
        return sorted(edges, key=lambda e: float(e.get("salience", 1.0)), reverse=True)

    def sample_seed_nodes(self, limit: int) -> List[str]:
        return list(self._g.nodes())[:limit]


class SVTSGenerator:
    """Synthesizes symbolically verifiable multi-hop tasks from G_macro and G_micro."""

    def __init__(self, g_macro: MacroGraphOracle, g_micro: MicroGraphReader) -> None:
        self.g_macro = g_macro
        self.g_micro = g_micro

    def synthesize_task(self, task_id: str, seed_id: str, target_hops: int, max_window: int = 10) -> SVTSTask:
        current = seed_id
        path: List[Tuple[str, str, str]] = []
        citations: List[Dict[str, Any]] = []
        visited: Set[str] = {seed_id}

        for _ in range(target_hops):
            src_label = self.g_micro.get_node_label(current)
            valid_rels = self.g_macro.allowed_outgoing_relations(src_label)
            candidates = []
            for rel in valid_rels:
                for edge in self.g_micro.get_outgoing_edges(current, rel)[:max_window]:
                    dst = edge["target_id"]
                    if dst not in visited and edge.get("verification_status") in ("VERIFIED", "PROVISIONAL"):
                        dst_label = self.g_micro.get_node_label(dst)
                        if self.g_macro.is_valid_edge_type(src_label, rel, dst_label):
                            candidates.append((rel, edge))
            if not candidates:
                break
            candidates.sort(key=lambda item: (1 if item[1].get("verification_status") == "VERIFIED" else 0, float(item[1].get("salience", 1.0))), reverse=True)
            rel, chosen = candidates[0]
            path.append((current, rel, chosen["target_id"]))
            citations.append(chosen["citation_span"])
            current = chosen["target_id"]
            visited.add(current)

        return SVTSTask(
            task_id=task_id,
            query=f"Trace verified {len(path)}-hop relation starting from {seed_id}.",
            seed_node_id=seed_id,
            gold_path=path,
            target_node_ids={current},
            gold_citations=citations,
            hop_count=len(path),
        )
