"""Layer 2b: Transactional, context-pocketed GraphStore with Mahāvrata vetoes and SQLite persistence."""

from __future__ import annotations

import copy, json, sqlite3, uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import networkx as nx

from karaka_kg.schema.contracts import BaseNodeContract, EdgeBehavior, MahavrataEdgeContract, NodeBehavior, resolve_edge_contract
from karaka_kg.schema.models import ContextPocket, MemoryTier, RegisteredNode, TypeRegistry


class InMemoryGraphStore:
    """Transactional GraphStore with (Sthala x Kala x Patra) pockets, memory tiers, and SQLite persistence."""

    def __init__(self) -> None:
        self.graph, self._pocket_edges, self.audit_log = nx.DiGraph(), {}, []

    def begin_tx(self) -> Dict[str, Any]:
        return {"tx_id": uuid.uuid4().hex[:12], "snapshot": copy.deepcopy(self.graph), "pe_snap": copy.deepcopy(self._pocket_edges), "audit_len": len(self.audit_log)}

    def upsert_node(self, tx: Dict[str, Any], node: RegisteredNode, pocket: Optional[ContextPocket] = None, memory_tier: MemoryTier = "PRAMA", contract: Optional[NodeBehavior] = None, ctx: Optional[Dict[str, Any]] = None) -> None:
        c = contract or BaseNodeContract(requires_citation=node.label in ("PredicateNode", "NominalNode"))
        ok, msg = c.check_admit(node.properties, ctx)
        if not ok:
            raise ValueError(f"{msg} ({node.node_id})")
        self.graph.add_node(node.node_id, label=node.label, status=node.status, pocket_key=(pocket.key() if pocket else ContextPocket().key()), memory_tier=memory_tier, **node.properties)

    def _merge_witness(self, prev: Dict[str, Any], props: Dict[str, Any], contract: Optional[EdgeBehavior] = None) -> Tuple[int, List[str]]:
        return resolve_edge_contract(props, contract).merge_witness(prev, props)

    def get_graph(self) -> nx.DiGraph:
        return self.graph

    def _put_edge(self, src: str, dst: str, pkey: str, data: Dict[str, Any], contract: Optional[EdgeBehavior] = None) -> None:
        prev = self._pocket_edges.get((src, dst, pkey))
        c = resolve_edge_contract(prev or data, contract)
        ok, msg = c.can_write(prev, data)
        if not ok:
            raise ValueError(f"{msg} ({src}->{dst})")
        self._pocket_edges[(src, dst, pkey)] = data
        self.graph.add_edge(src, dst, **data)

    def upsert_edge(self, tx: Dict[str, Any], edge_type: str, src_id: str, dst_id: str, props: Dict[str, Any], pocket: Optional[ContextPocket] = None, memory_tier: MemoryTier = "PRAMA", contract: Optional[EdgeBehavior] = None) -> None:
        if src_id not in self.graph or dst_id not in self.graph:
            raise ValueError(f"Cannot add edge {edge_type}: missing endpoint ({src_id} -> {dst_id})")
        pkey = pocket.key() if pocket else ContextPocket().key()
        w_cnt, wids = self._merge_witness(self._pocket_edges.get((src_id, dst_id, pkey), {}), props, contract)
        self._put_edge(src_id, dst_id, pkey, {**props, "rel_type": edge_type, "pocket_key": pkey, "memory_tier": memory_tier, "salience": float(props.get("salience", 1.0)), "witness_count": w_cnt, "witness_ids": wids}, contract)

    def merge_subgraph(self, tx: Dict[str, Any], external: nx.DiGraph, g_macro: TypeRegistry, pocket: Optional[ContextPocket] = None, memory_tier: MemoryTier = "PRAMA") -> int:
        """Generically ingests an external KG subgraph into a scoped pocket under G_macro conformance."""
        pkey, added = (pocket.key() if pocket else ContextPocket().key()), 0
        for nid, data in external.nodes(data=True):
            if str(data.get("label", "")) not in g_macro.node_labels:
                raise ValueError(f"G_macro rejected node {nid!r}")
            self.graph.add_node(nid, **{**data, "pocket_key": data.get("pocket_key", pkey), "memory_tier": data.get("memory_tier", memory_tier)})
        for src, dst, edata in external.edges(data=True):
            rel, s_lbl, d_lbl = str(edata.get("rel_type", "")), str(self.graph.nodes[src].get("label", "")), str(self.graph.nodes[dst].get("label", ""))
            if not g_macro.is_valid_edge_type(s_lbl, rel, d_lbl):
                raise ValueError(f"G_macro rejected edge ({s_lbl}, {rel}, {d_lbl})")
            epkey = str(edata.get("pocket_key", pkey))
            w_cnt, wids = self._merge_witness(self._pocket_edges.get((src, dst, epkey), {}), edata)
            self._put_edge(src, dst, epkey, {**edata, "pocket_key": epkey, "memory_tier": edata.get("memory_tier", memory_tier), "salience": float(edata.get("salience", 1.0)), "witness_count": w_cnt, "witness_ids": wids})
            added += 1
        return added

    def _iter_edges(self):
        return ((s, d, data) for (s, d, _), data in self._pocket_edges.items()) if self._pocket_edges else self.graph.edges(data=True)

    def query_pocket(self, pocket: ContextPocket, memory_tier: Optional[MemoryTier] = None, inherit_samanya: bool = False) -> nx.DiGraph:
        """YS 2.31 Mahāvrata: SADHARANA INHIBITORY vetoes always apply regardless of pocket/alias/inherit_samanya."""
        pkey, allowed_keys = pocket.key(), {pocket.key()}
        if inherit_samanya:
            for anc in pocket.lineage():
                allowed_keys.add(anc.key())
                sp, kp = anc.sthala.split("/"), anc.kala.split("/")
                for i in range(1, len(sp) + 1):
                    for j in range(1, len(kp) + 1):
                        allowed_keys.add(ContextPocket("/".join(sp[:i]), "/".join(kp[:j]), anc.patra, anc.parampara).key())
                        if anc.norm_origin != "SASTRA":
                            allowed_keys.add(ContextPocket("/".join(sp[:i]), "/".join(kp[:j]), anc.patra, anc.parampara, norm_origin=anc.norm_origin).key())
        allowed_frozen, sub = frozenset(allowed_keys), nx.DiGraph()
        for src, dst, edata in self._iter_edges():
            epkey, ec = str(edata.get("pocket_key", "")), resolve_edge_contract(edata)
            is_mv = isinstance(ec, MahavrataEdgeContract)
            if not ec.applies_to(pocket, epkey, allowed_frozen) or (not is_mv and memory_tier is not None and edata.get("memory_tier") != memory_tier):
                continue
            if (src, dst) in sub.edges() and isinstance(resolve_edge_contract(sub[src][dst]), MahavrataEdgeContract):
                continue
            if (src, dst) in sub.edges() and epkey != pkey and not is_mv:
                continue
            sub.add_node(src, **self.graph.nodes[src]); sub.add_node(dst, **self.graph.nodes[dst]); sub.add_edge(src, dst, **edata)
        return sub

    def query_patra_adhikaras(self, patra: str, sthala: Optional[str] = None, kala: Optional[str] = None) -> nx.DiGraph:
        """Gathers all Adhikāra pockets for a Pātra plus universal SADHARANA Mahāvrata vetoes."""
        sub = nx.DiGraph()
        for src, dst, edata in self._iter_edges():
            parts, is_mv = str(edata.get("pocket_key", "")).split("|"), isinstance(resolve_edge_contract(edata), MahavrataEdgeContract)
            if not is_mv and (len(parts) < 3 or parts[2].split("@")[0] != patra or (sthala and parts[0] != sthala) or (kala and parts[1] != kala)):
                continue
            sub.add_node(src, **self.graph.nodes[src]); sub.add_node(dst, **self.graph.nodes[dst]); sub.add_edge(src, dst, **edata)
        return sub

    def reinforce_samskara(self, tx: Dict[str, Any], src_id: str, dst_id: str, delta: float = 0.5) -> float:
        cur = round(float(self.graph[src_id][dst_id].get("salience", 1.0)) + delta, 4)
        self.graph[src_id][dst_id]["salience"] = cur
        for (s, d, _), ed in self._pocket_edges.items():
            if s == src_id and d == dst_id:
                ed["salience"] = cur
        return cur

    def apply_samskara_decay(self, factor: float = 0.9) -> None:
        for _, _, ed in self.graph.edges(data=True):
            ed["salience"] = resolve_edge_contract(ed).decay(float(ed.get("salience", 1.0)), factor)
        for ed in self._pocket_edges.values():
            ed["salience"] = resolve_edge_contract(ed).decay(float(ed.get("salience", 1.0)), factor)

    def save_sqlite(self, db_path: str | Path) -> Path:
        target = Path(db_path); target.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(target) as conn:
            for ddl in ("CREATE TABLE IF NOT EXISTS nodes (id TEXT PRIMARY KEY, data TEXT NOT NULL)", "CREATE TABLE IF NOT EXISTS edges (src TEXT NOT NULL, dst TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY (src, dst))", "CREATE TABLE IF NOT EXISTS pocket_edges (src TEXT NOT NULL, dst TEXT NOT NULL, pkey TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY (src, dst, pkey))", "CREATE TABLE IF NOT EXISTS audit_log (seq INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL)"):
                conn.execute(ddl)
            for tbl in ("nodes", "edges", "pocket_edges", "audit_log"):
                conn.execute(f"DELETE FROM {tbl}")
            conn.executemany("INSERT INTO nodes VALUES (?, ?)", [(str(n), json.dumps(d)) for n, d in self.graph.nodes(data=True)])
            conn.executemany("INSERT INTO edges VALUES (?, ?, ?)", [(str(u), str(v), json.dumps(d)) for u, v, d in self.graph.edges(data=True)])
            conn.executemany("INSERT INTO pocket_edges VALUES (?, ?, ?, ?)", [(s, d, p, json.dumps(data)) for (s, d, p), data in self._pocket_edges.items()])
            conn.executemany("INSERT INTO audit_log (data) VALUES (?)", [(json.dumps(e, default=str),) for e in self.audit_log])
        return target

    @classmethod
    def load_sqlite(cls, db_path: str | Path) -> "InMemoryGraphStore":
        inst = cls()
        with sqlite3.connect(db_path) as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for nid, raw in conn.execute("SELECT id, data FROM nodes"):
                inst.graph.add_node(nid, **json.loads(raw))
            for src, dst, raw in conn.execute("SELECT src, dst, data FROM edges"):
                d = json.loads(raw); inst.graph.add_edge(src, dst, **d); inst._pocket_edges[(src, dst, str(d.get("pocket_key", ContextPocket().key())))] = d
            if "pocket_edges" in tables:
                for src, dst, pkey, raw in conn.execute("SELECT src, dst, pkey, data FROM pocket_edges"):
                    inst._pocket_edges[(src, dst, pkey)] = json.loads(raw)
            if "audit_log" in tables:
                inst.audit_log = [json.loads(raw) for (raw,) in conn.execute("SELECT data FROM audit_log ORDER BY seq")]
        return inst

    def write_audit_log(self, tx: Dict[str, Any], clause_id: str, rejected: List[Tuple[Dict[str, Any], str]]) -> None:
        self.audit_log.append({"tx_id": tx["tx_id"], "clause_id": clause_id, "rejected": rejected})

    def apply_kala_maryada_decay(self, decay_factor: float = 0.5) -> int:
        """Yoga Sūtra 1.11 / 3.13 Kāla-Maryādā: decays uncorroborated SMRTI or LOKA_PRAVADA salience."""
        count = 0
        for _, _, d in self.graph.edges(data=True):
            if d.get("memory_tier") == "SMRTI" or d.get("pramana_type") == "LOKA_PRAVADA":
                d["salience"] = resolve_edge_contract(d).decay(float(d.get("salience", 1.0)), decay_factor); count += 1
        for d in self._pocket_edges.values():
            if d.get("memory_tier") == "SMRTI" or d.get("pramana_type") == "LOKA_PRAVADA":
                d["salience"] = resolve_edge_contract(d).decay(float(d.get("salience", 1.0)), decay_factor)
        return count

    def commit_tx(self, tx: Dict[str, Any]) -> str:
        return str(tx["tx_id"])

    def rollback_tx(self, tx: Dict[str, Any]) -> None:
        self.graph, self._pocket_edges = tx["snapshot"], tx["pe_snap"]; del self.audit_log[tx["audit_len"] :]
