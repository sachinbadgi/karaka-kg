"""Layer 2b: Transactional, context-pocketed GraphStore with SQLite Saṁskāra persistence."""

from __future__ import annotations

import copy
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import networkx as nx

from karaka_kg.schema.models import ContextPocket, MemoryTier, RegisteredNode, TypeRegistry


class InMemoryGraphStore:
    """Transactional GraphStore with (Sthala x Kala x Patra) pockets, memory tiers, and SQLite persistence."""

    def __init__(self) -> None:
        self.graph = nx.DiGraph()
        self.audit_log: List[Dict[str, Any]] = []

    def begin_tx(self) -> Dict[str, Any]:
        return {"tx_id": uuid.uuid4().hex[:12], "snapshot": copy.deepcopy(self.graph), "audit_len": len(self.audit_log)}

    def upsert_node(self, tx: Dict[str, Any], node: RegisteredNode, pocket: Optional[ContextPocket] = None, memory_tier: MemoryTier = "PRAMA") -> None:
        if node.label in ("PredicateNode", "NominalNode") and not node.properties.get("citation_span"):
            raise ValueError(f"Provenance required: {node.node_id} missing citation_span")
        pkey = pocket.key() if pocket else ContextPocket().key()
        self.graph.add_node(node.node_id, label=node.label, status=node.status, pocket_key=pkey, memory_tier=memory_tier, **node.properties)

    def _next_witness_count(self, src_id: str, dst_id: str, pkey: str, props: Dict[str, Any]) -> int:
        prev = self.graph.get_edge_data(src_id, dst_id) or {}
        return int(prev.get("witness_count", 0)) + 1 if prev.get("pocket_key") == pkey else int(props.get("witness_count", 1))

    def get_graph(self) -> nx.DiGraph:
        return self.graph

    def upsert_edge(self, tx: Dict[str, Any], edge_type: str, src_id: str, dst_id: str, props: Dict[str, Any], pocket: Optional[ContextPocket] = None, memory_tier: MemoryTier = "PRAMA") -> None:
        if src_id not in self.graph or dst_id not in self.graph:
            raise ValueError(f"Cannot add edge {edge_type}: missing endpoint ({src_id} -> {dst_id})")
        pkey = pocket.key() if pocket else ContextPocket().key()
        w_cnt = self._next_witness_count(src_id, dst_id, pkey, props)
        self.graph.add_edge(src_id, dst_id, rel_type=edge_type, pocket_key=pkey, memory_tier=memory_tier, salience=float(props.get("salience", 1.0)), witness_count=w_cnt, **props)

    def merge_subgraph(self, tx: Dict[str, Any], external: nx.DiGraph, g_macro: TypeRegistry, pocket: Optional[ContextPocket] = None, memory_tier: MemoryTier = "PRAMA") -> int:
        """Generically ingests an external KG subgraph into a scoped pocket under G_macro conformance."""
        pkey = pocket.key() if pocket else ContextPocket().key()
        for nid, data in external.nodes(data=True):
            label = str(data.get("label", ""))
            if label not in g_macro.node_labels:
                raise ValueError(f"G_macro rejected node {nid!r} with unknown label {label!r}")
            self.graph.add_node(nid, **{**data, "pocket_key": data.get("pocket_key", pkey), "memory_tier": data.get("memory_tier", memory_tier)})
        added = 0
        for src, dst, edata in external.edges(data=True):
            rel = str(edata.get("rel_type", ""))
            s_lbl, d_lbl = str(self.graph.nodes[src].get("label", "")), str(self.graph.nodes[dst].get("label", ""))
            if not g_macro.is_valid_edge_type(s_lbl, rel, d_lbl):
                raise ValueError(f"G_macro rejected edge ({s_lbl}, {rel}, {d_lbl})")
            epkey = edata.get("pocket_key", pkey)
            w_cnt = self._next_witness_count(src, dst, epkey, edata)
            self.graph.add_edge(src, dst, **{**edata, "pocket_key": epkey, "memory_tier": edata.get("memory_tier", memory_tier), "salience": float(edata.get("salience", 1.0)), "witness_count": w_cnt})
            added += 1
        return added

    def query_pocket(self, pocket: ContextPocket, memory_tier: Optional[MemoryTier] = None, inherit_samanya: bool = False) -> nx.DiGraph:
        """Returns a scoped subgraph view; with inherit_samanya=True, inherits parent Sthala/Kala norms (Viśeṣa overrides Sāmānya)."""
        pkey = pocket.key()
        allowed_keys = {pkey}
        if inherit_samanya:
            sthala_p, kala_p = pocket.sthala.split("/"), pocket.kala.split("/")
            for i in range(1, len(sthala_p) + 1):
                for j in range(1, len(kala_p) + 1):
                    allowed_keys.add(ContextPocket("/".join(sthala_p[:i]), "/".join(kala_p[:j]), pocket.patra, pocket.parampara).key())
                    if pocket.norm_origin != "SASTRA":
                        allowed_keys.add(ContextPocket("/".join(sthala_p[:i]), "/".join(kala_p[:j]), pocket.patra, pocket.parampara, norm_origin=pocket.norm_origin).key())
        sub = nx.DiGraph()
        for src, dst, edata in self.graph.edges(data=True):
            epkey = edata.get("pocket_key")
            if epkey in allowed_keys and (memory_tier is None or edata.get("memory_tier") == memory_tier):
                if (src, dst) in sub.edges() and epkey != pkey:
                    continue
                sub.add_node(src, **self.graph.nodes[src])
                sub.add_node(dst, **self.graph.nodes[dst])
                sub.add_edge(src, dst, **edata)
        return sub

    def query_patra_adhikaras(self, patra: str, sthala: Optional[str] = None, kala: Optional[str] = None) -> nx.DiGraph:
        """Gathers all Adhikāra (thinking-hat) pockets for a Pātra at optional Sthala/Kala."""
        sub = nx.DiGraph()
        for src, dst, edata in self.graph.edges(data=True):
            epkey = str(edata.get("pocket_key", ""))
            parts = epkey.split("|")
            if len(parts) < 3 or parts[2].split("@")[0] != patra:
                continue
            if (sthala and parts[0] != sthala) or (kala and parts[1] != kala):
                continue
            sub.add_node(src, **self.graph.nodes[src]); sub.add_node(dst, **self.graph.nodes[dst])
            sub.add_edge(src, dst, **edata)
        return sub

    def reinforce_samskara(self, tx: Dict[str, Any], src_id: str, dst_id: str, delta: float = 0.5) -> float:
        cur = float(self.graph[src_id][dst_id].get("salience", 1.0))
        self.graph[src_id][dst_id]["salience"] = round(cur + delta, 4)
        return float(self.graph[src_id][dst_id]["salience"])

    def apply_samskara_decay(self, factor: float = 0.9) -> None:
        for _, _, edata in self.graph.edges(data=True):
            edata["salience"] = round(float(edata.get("salience", 1.0)) * factor, 4)

    def save_sqlite(self, db_path: str | Path) -> Path:
        target = Path(db_path); target.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(target) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS nodes (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
            conn.execute("CREATE TABLE IF NOT EXISTS edges (src TEXT NOT NULL, dst TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY (src, dst))")
            conn.execute("DELETE FROM nodes"); conn.execute("DELETE FROM edges")
            conn.executemany("INSERT INTO nodes VALUES (?, ?)", [(str(n), json.dumps(d)) for n, d in self.graph.nodes(data=True)])
            conn.executemany("INSERT INTO edges VALUES (?, ?, ?)", [(str(u), str(v), json.dumps(d)) for u, v, d in self.graph.edges(data=True)])
        return target

    @classmethod
    def load_sqlite(cls, db_path: str | Path) -> "InMemoryGraphStore":
        inst = cls()
        with sqlite3.connect(db_path) as conn:
            for nid, raw in conn.execute("SELECT id, data FROM nodes"):
                inst.graph.add_node(nid, **json.loads(raw))
            for src, dst, raw in conn.execute("SELECT src, dst, data FROM edges"):
                inst.graph.add_edge(src, dst, **json.loads(raw))
        return inst

    def write_audit_log(self, tx: Dict[str, Any], clause_id: str, rejected: List[Tuple[Dict[str, Any], str]]) -> None:
        self.audit_log.append({"tx_id": tx["tx_id"], "clause_id": clause_id, "rejected": rejected})

    def apply_kala_maryada_decay(self, decay_factor: float = 0.5) -> int:
        """Yoga Sūtra 1.11 / 3.13 Kāla-Maryādā: decays uncorroborated SMRTI or LOKA_PRAVADA salience."""
        count = 0
        for _, _, d in self.graph.edges(data=True):
            if d.get("memory_tier") == "SMRTI" or d.get("pramana_type") == "LOKA_PRAVADA":
                d["salience"] = round(float(d.get("salience", 1.0)) * decay_factor, 4)
                count += 1
        return count

    def commit_tx(self, tx: Dict[str, Any]) -> str:
        return str(tx["tx_id"])

    def rollback_tx(self, tx: Dict[str, Any]) -> None:
        self.graph = tx["snapshot"]
        del self.audit_log[tx["audit_len"] :]
