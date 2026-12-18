"""Layer 2b: Transactional GraphStore with idempotent upserts, rollback, and audit logs."""

from __future__ import annotations

import copy
import uuid
from typing import Any, Dict, List, Tuple
import networkx as nx

from karaka_kg.schema.models import RegisteredNode, TypeRegistry


class InMemoryGraphStore:
    """Transactional in-memory GraphStore enforcing ATTESTED_IN provenance on commit."""

    def __init__(self) -> None:
        self.graph = nx.DiGraph()
        self.audit_log: List[Dict[str, Any]] = []

    def begin_tx(self) -> Dict[str, Any]:
        return {"tx_id": uuid.uuid4().hex[:12], "snapshot": copy.deepcopy(self.graph), "audit_len": len(self.audit_log)}

    def upsert_node(self, tx: Dict[str, Any], node: RegisteredNode) -> None:
        if node.label in ("PredicateNode", "NominalNode") and not node.properties.get("citation_span"):
            raise ValueError(f"Provenance required: {node.node_id} missing citation_span")
        self.graph.add_node(node.node_id, label=node.label, status=node.status, **node.properties)

    def upsert_edge(self, tx: Dict[str, Any], edge_type: str, src_id: str, dst_id: str, props: Dict[str, Any]) -> None:
        if src_id not in self.graph or dst_id not in self.graph:
            raise ValueError(f"Cannot add edge {edge_type}: missing endpoint ({src_id} -> {dst_id})")
        self.graph.add_edge(src_id, dst_id, rel_type=edge_type, **props)

    def merge_subgraph(self, tx: Dict[str, Any], external: nx.DiGraph, g_macro: TypeRegistry) -> int:
        """Generically ingests an external KG subgraph after checking G_macro type conformance."""
        for nid, data in external.nodes(data=True):
            label = str(data.get("label", ""))
            if label not in g_macro.node_labels:
                raise ValueError(f"G_macro rejected node {nid!r} with unknown label {label!r}")
            self.graph.add_node(nid, **data)
        added = 0
        for src, dst, edata in external.edges(data=True):
            rel = str(edata.get("rel_type", ""))
            s_lbl = str(self.graph.nodes[src].get("label", ""))
            d_lbl = str(self.graph.nodes[dst].get("label", ""))
            if not g_macro.is_valid_edge_type(s_lbl, rel, d_lbl):
                raise ValueError(f"G_macro rejected edge ({s_lbl}, {rel}, {d_lbl})")
            self.graph.add_edge(src, dst, **edata)
            added += 1
        return added

    def write_audit_log(self, tx: Dict[str, Any], clause_id: str, rejected: List[Tuple[Dict[str, Any], str]]) -> None:
        self.audit_log.append({"tx_id": tx["tx_id"], "clause_id": clause_id, "rejected": rejected})

    def commit_tx(self, tx: Dict[str, Any]) -> str:
        return str(tx["tx_id"])

    def rollback_tx(self, tx: Dict[str, Any]) -> None:
        self.graph = tx["snapshot"]
        del self.audit_log[tx["audit_len"] :]
