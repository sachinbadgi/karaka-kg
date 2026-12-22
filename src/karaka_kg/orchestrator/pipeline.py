"""Layer 3b: Propose -> Verify -> Commit -> SVTS orchestrator."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Protocol, Tuple

from karaka_kg.schema.models import CitationSpan, ContextPocket, MemoryTier, RegisteredNode, TypeRegistry
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.store.graph_engine import compute_query_coverage_subgraph, evaluate_pratipaksa
from karaka_kg.svts.generator import NetworkXMicroReader, SVTSGenerator, SVTSTask
from karaka_kg.validator.karaka_rules import KarakaValidator
from karaka_kg.validator.nyaya_logic import PancavayavaProof, build_proof, classify_hetvabhasa


class LLMMapperProtocol(Protocol):
    def map_clause(self, clause_payload: Dict[str, Any], candidate_sutras: List[Dict[str, Any]]) -> Dict[str, Any]: ...


class FetcherProtocol(Protocol):
    def fetch(self, source_url: str, corpus_id: str, pocket: ContextPocket, source_tier: str = "APTA_VAKYA") -> Dict[str, Any]: ...


class GraphStoreProtocol(Protocol):
    def begin_tx(self) -> Any: ...
    def get_graph(self) -> Any: ...
    def upsert_node(self, tx: Any, node: RegisteredNode, pocket: Optional[ContextPocket] = None, memory_tier: MemoryTier = "PRAMA") -> None: ...
    def upsert_edge(self, tx: Any, edge_type: str, src_id: str, dst_id: str, props: Dict[str, Any], pocket: Optional[ContextPocket] = None, memory_tier: MemoryTier = "PRAMA") -> None: ...
    def query_pocket(self, pocket: ContextPocket, memory_tier: Optional[MemoryTier] = None) -> Any: ...
    def write_audit_log(self, tx: Any, clause_id: str, rejected: List[Tuple[Dict[str, Any], str]]) -> None: ...
    def commit_tx(self, tx: Any) -> str: ...
    def rollback_tx(self, tx: Any) -> None: ...


class KarakaPipelineOrchestrator:
    """Coordinates clause ingestion, LLM mapping, NodeRegistry staging, validation, and GraphStore commit."""

    def __init__(
        self,
        mapper: LLMMapperProtocol,
        registry: NodeRegistry,
        validator: KarakaValidator,
        graph_store: GraphStoreProtocol,
        svts_generator: Optional[SVTSGenerator] = None,
    ) -> None:
        self.mapper = mapper
        self.registry = registry
        self.validator = validator
        self.graph_store = graph_store
        self.svts_generator = svts_generator

    def process_clause(
        self,
        clause_payload: Dict[str, Any],
        candidate_sutras: List[Dict[str, Any]],
        pocket: Optional[ContextPocket] = None,
    ) -> Dict[str, Any]:
        raw = self.mapper.map_clause(clause_payload, candidate_sutras)
        pred_spec = raw["predicate"]
        pred_span = CitationSpan.from_dict(pred_spec["citation_span"])
        pred_node = self.registry.register_predicate(
            span=pred_span,
            surface=pred_spec["surface_form"],
            lemma=pred_spec["lemma"],
            dhatu_code=pred_spec["dhatu_id"],
            lakara=pred_spec["lakara"],
            prayoga=pred_spec["prayoga"],
            purusa=pred_spec["purusa"],
            vacana=pred_spec["vacana"],
            is_krdanta=pred_spec.get("is_krdanta", False),
            has_nic_causative=pred_spec.get("has_nic_causative", False),
        )

        np_nodes: Dict[str, RegisteredNode] = {}
        np_spans: Dict[str, CitationSpan] = {}
        for np_spec in raw["nominals"]:
            np_span = CitationSpan.from_dict(np_spec["citation_span"])
            np_spans[np_spec["local_ref"]] = np_span
            np_nodes[np_spec["local_ref"]] = self.registry.register_nominal(
                span=np_span,
                surface=np_spec["surface_form"],
                lemma=np_spec["lemma"],
                vibhakti=np_spec["vibhakti"],
                vacana=np_spec["vacana"],
                linga=np_spec["linga"],
                purusa=np_spec.get("purusa", "PRATHAMA"),
            )

        staged_edges: List[Dict[str, Any]] = []
        for edge in raw["candidate_edges"]:
            target_node = np_nodes[edge["target_local_ref"]]
            staged_edges.append(
                {
                    "predicate_id": pred_node.node_id,
                    "target_node_id": target_node.node_id,
                    "target_np": {**target_node.properties, "token_id": edge["target_local_ref"]},
                    "role": edge["role"],
                    "sutra_ref": edge["sutra_ref"],
                    "morph_confidence": edge["morph_confidence"],
                    "citation_span": np_spans[edge["target_local_ref"]],
                    "predicate_span": pred_span,
                    "source_hash": pred_span.source_hash,
                }
            )

        prama_g = self.graph_store.query_pocket(pocket, memory_tier="PRAMA") if pocket is not None else self.graph_store.get_graph()
        existing_prama = {(u, v): str(d["role"]) for u, v, d in (prama_g.edges(data=True) if prama_g is not None else ()) if d.get("rel_type") == "HAS_KARAKA" and d.get("role") and d.get("memory_tier", "PRAMA") == "PRAMA"}
        report = self.validator.validate_clause_graph(
            clause_id=clause_payload["clause_id"],
            predicate={**pred_node.properties, "linga": pred_spec.get("linga")},
            candidate_edges=staged_edges,
            existing_prama=existing_prama or None,
        )

        tx = self.graph_store.begin_tx()
        try:
            committed_nodes = {pred_node.node_id: pred_node}
            for edge in report["committed_edges"]:
                target_reg = self.registry.get_node(edge["target_node_id"])
                if target_reg is not None:
                    committed_nodes[edge["target_node_id"]] = target_reg

            for nid, node in committed_nodes.items():
                self.registry.mark_verified(nid)
                self.graph_store.upsert_node(tx, node, pocket=pocket, memory_tier="PRAMA")

            now_iso = datetime.now(timezone.utc).isoformat()
            for edge in report["committed_edges"]:
                edge_id = f"HAS_KARAKA:{edge['predicate_id']}->{edge['target_node_id']}:{edge['role']}"
                self.graph_store.upsert_edge(
                    tx=tx,
                    edge_type="HAS_KARAKA",
                    src_id=edge["predicate_id"],
                    dst_id=edge["target_node_id"],
                    props={
                        "edge_id": edge_id,
                        "role": edge["role"],
                        "sutra_ref": edge["sutra_ref"],
                        "verification_status": edge["verification_status"],
                        "morph_confidence": edge["morph_confidence"],
                        "final_confidence": edge["final_confidence"],
                        "citation_span": edge["citation_span"].__dict__,
                        "validated_at": now_iso,
                    },
                    pocket=pocket,
                    memory_tier="PRAMA",
                )

            if report["rejected_edges"]:
                self.graph_store.write_audit_log(tx, clause_payload["clause_id"], report["rejected_edges"])
                for _, reason in (report["rejected_edges"] if hasattr(self.mapper, "record_rejection") else ()):
                    self.mapper.record_rejection(reason)

            tx_id = self.graph_store.commit_tx(tx)
            rej_reasons = [str(r) for _, r in report["rejected_edges"]]
            fallacies = classify_hetvabhasa(
                is_contradicted=any("DHRTI" in r or "CONTRADICTION" in r for r in rej_reasons),
                has_unproven_premise=any("CITATION" in r or "I1_" in r or "I2_" in r for r in rej_reasons),
            )
            proof: Optional[PancavayavaProof] = None
            if report["committed_edges"] and not fallacies:
                e0 = report["committed_edges"][0]
                proof = build_proof(
                    claim=f"{pred_node.node_id}->{e0['target_node_id']}:{e0['role']}",
                    reason=f"Validated by {e0['sutra_ref']} (G1-G6 & I1-I5)",
                    example=f"Sūtra rule {e0['sutra_ref']}",
                    application=f"Pocket {(pocket or ContextPocket()).key()} hash={pred_span.source_hash[:12]}",
                    fallacies=fallacies,
                )
            svts_tasks: List[SVTSTask] = []
            if self.svts_generator is not None and report["committed_edges"]:
                svts_tasks.append(self.svts_generator.synthesize_task(f"SVTS_{tx_id}", pred_node.node_id, target_hops=2))
            return {
                "tx_id": tx_id,
                "committed_edge_count": len(report["committed_edges"]),
                "rejected_edge_count": len(report["rejected_edges"]),
                "hetvabhasa_codes": fallacies,
                "pancavayava_proof": proof,
                "svts_tasks": svts_tasks,
            }
        except Exception:
            self.graph_store.rollback_tx(tx)
            raise

    def answer_on_demand(
        self, clause_id: str, pocket: ContextPocket, fetcher: FetcherProtocol, source_url: str, corpus_id: str,
        candidate_sutras: List[Dict[str, Any]], min_edges: int = 1, min_witness_depth: int = 1,
        corroboration_sources: Optional[List[Tuple[str, str]]] = None, inherit_samanya: bool = False,
        expected_roles: Tuple[str, ...] = (), desacara_sources: Optional[List[Tuple[str, str]]] = None,
    ) -> Dict[str, Any]:
        """Nyāya Saṁśaya -> Parīkṣā -> Nirṇaya: fetches on miss, shallow depth, missing Deśācāra, or Anupalabdhi."""
        q_kw: Dict[str, Any] = {"memory_tier": "PRAMA", **({"inherit_samanya": True} if inherit_samanya else {})}
        sub = self.graph_store.query_pocket(pocket, **q_kw)
        fetched, corroboration_fetches, desacara_fetches = False, 0, 0

        def _ingest(cid: str, url: str, corp: str, pkt: ContextPocket = pocket, tier: str = "APTA_VAKYA") -> None:
            try:
                doc_data = fetcher.fetch(url, corp, pkt, source_tier=tier)
            except TypeError:
                doc_data = fetcher.fetch(url, corp, pkt)
            if hasattr(self.validator.corpus_store, "register_lines"):
                self.validator.corpus_store.register_lines(corp, doc_data["lines"], doc_data["sha256"])
            self.process_clause({"clause_id": cid, "tokens": doc_data["lines"][0], "source_hash": doc_data["sha256"]}, candidate_sutras, pocket=pkt)

        if sub.number_of_edges() < min_edges:
            _ingest(clause_id, source_url, corpus_id)
            sub = self.graph_store.query_pocket(pocket, **q_kw)
            fetched = True

        if desacara_sources:
            des_pkt = ContextPocket(pocket.sthala, pocket.kala, pocket.patra, pocket.parampara, pocket.adhikara, norm_origin="DESACARA")
            if self.graph_store.query_pocket(des_pkt).number_of_edges() == 0:
                for idx, (d_url, d_corp) in enumerate(desacara_sources):
                    _ingest(f"{clause_id}_DES_{idx}", d_url, d_corp, pkt=des_pkt, tier="LOKA_PRAVADA")
                    desacara_fetches += 1

        doubts = self.detect_anupalabdhi_samsaya(pocket, expected_roles, persist=True) if expected_roles else []
        seeds = [n for n, d in sub.nodes(data=True) if d.get("label") == "PredicateNode"]
        cov = compute_query_coverage_subgraph(sub, seeds, min_witness_depth=min_witness_depth) if seeds else {"meets_depth": True, "is_complete": True, "shallow_edges": [], "norm_scores": {}}
        for idx, (extra_url, extra_corp) in enumerate(corroboration_sources or []):
            if cov.get("is_complete", cov.get("meets_depth", True)):
                break
            _ingest(f"{clause_id}_CORR_{idx}", extra_url, extra_corp)
            corroboration_fetches += 1
            sub = self.graph_store.query_pocket(pocket, **q_kw)
            seeds = [n for n, d in sub.nodes(data=True) if d.get("label") == "PredicateNode"]
            cov = compute_query_coverage_subgraph(sub, seeds, min_witness_depth=min_witness_depth) if seeds else cov

        macro = self.svts_generator.g_macro if self.svts_generator is not None else TypeRegistry()
        tasks = [SVTSGenerator(macro, NetworkXMicroReader(sub)).synthesize_task(f"JIT_{clause_id}_{i}", s, target_hops=2) for i, s in enumerate(seeds)]
        return {
            "pocket_key": pocket.key(), "fetched_on_demand": fetched, "corroboration_fetches": corroboration_fetches,
            "desacara_fetches": desacara_fetches, "edge_count": sub.number_of_edges(),
            "meets_depth": cov.get("meets_depth", True), "is_complete": cov.get("is_complete", True),
            "samsaya_doubts": doubts, "pratipaksa_passed": all(evaluate_pratipaksa(sub, s)["passes_tarka"] for s in seeds),
            "shallow_edges": cov.get("shallow_edges", []), "norm_scores": cov.get("norm_scores", {}), "svts_tasks": tasks,
        }

    def detect_anupalabdhi_samsaya(self, pocket: ContextPocket, expected_roles: Tuple[str, ...], persist: bool = False) -> List[Dict[str, Any]]:
        """Nyāya Anupalabdhi: flags PredicateNodes missing expected Kāraka witnesses as structured Saṁśaya."""
        sub = self.graph_store.query_pocket(pocket, memory_tier="PRAMA")
        doubts: List[Dict[str, Any]] = []
        tx = self.graph_store.begin_tx() if persist else None
        try:
            for nid, nd in sub.nodes(data=True):
                if nd.get("label") != "PredicateNode":
                    continue
                present_roles = {str(ed.get("role", "")) for _, _, ed in sub.out_edges(nid, data=True)}
                missing = [r for r in expected_roles if r not in present_roles]
                if missing:
                    doubts.append({"predicate_id": nid, "pocket_key": pocket.key(), "memory_tier": "ABHAVA", "missing_roles": missing})
                    if tx is not None:
                        for role in missing:
                            dst_id = f"ANUPALABDHI:{role}"
                            self.graph_store.upsert_node(tx, RegisteredNode(node_id=dst_id, label="NominalNode", natural_key={"role": role}, properties={"surface_form": f"Missing {role}", "citation_span": nd.get("citation_span")}), pocket=pocket, memory_tier="ABHAVA")
                            self.graph_store.upsert_edge(tx, "HAS_KARAKA", nid, dst_id, {"role": role}, pocket=pocket, memory_tier="ABHAVA")
            if tx is not None:
                self.graph_store.commit_tx(tx)
        except Exception:
            if tx is not None:
                self.graph_store.rollback_tx(tx)
            raise
        return doubts

    def assimilate_vyapti_to_samanya(self, min_pockets: int = 2, required_upadhi: Optional[str] = None) -> List[Dict[str, Any]]:
        """Nididhyāsana / Vyāpti-Graha with optional Upādhi limiting condition guarding against overgeneralization."""
        g = self.graph_store.get_graph()
        if g is None:
            return []
        buckets: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
        for u, v, d in g.edges(data=True):
            if d.get("memory_tier") != "PRAMA":
                continue
            key = (str(g.nodes[u].get("lemma", "")), str(d.get("role", "")), str(g.nodes[v].get("lemma", "")))
            entry = buckets.setdefault(key, {"pockets": set(), "targets": set(), "span": g.nodes[u].get("citation_span"), "upadhis": set()})
            entry["pockets"].add(str(d.get("pocket_key", "")))
            entry["targets"].add(v)
            if d.get("upadhi"):
                entry["upadhis"].add(str(d["upadhi"]))
        promoted: List[Dict[str, Any]] = []
        samanya = ContextPocket()
        tx = self.graph_store.begin_tx()
        try:
            for pat, info in buckets.items():
                upadhi_ok = required_upadhi is None or required_upadhi in info["upadhis"]
                if upadhi_ok and len(info["pockets"]) >= min_pockets and all(evaluate_pratipaksa(g, t)["passes_tarka"] for t in info["targets"]):
                    pid, nid = f"VYAPTI_P:{pat[0]}:{pat[1]}", f"VYAPTI_N:{pat[2]}"
                    span = info["span"] or {"corpus_id": "vyapti_samanya"}
                    self.graph_store.upsert_node(tx, RegisteredNode(pid, "PredicateNode", {"vyapti": pat[0]}, {"lemma": pat[0], "citation_span": span}), pocket=samanya, memory_tier="SAMSKARA")
                    self.graph_store.upsert_node(tx, RegisteredNode(nid, "NominalNode", {"vyapti": pat[2]}, {"lemma": pat[2], "citation_span": span}), pocket=samanya, memory_tier="SAMSKARA")
                    ep: Dict[str, Any] = {"role": pat[1], "exemplified_by": sorted(info["targets"])}
                    if required_upadhi is not None:
                        ep["upadhi"] = required_upadhi
                    self.graph_store.upsert_edge(tx, "HAS_KARAKA", pid, nid, ep, pocket=samanya, memory_tier="SAMSKARA")
                    promoted.append({"pattern": pat, "pockets": len(info["pockets"]), "exemplars": sorted(info["targets"]), **({"upadhi": required_upadhi} if required_upadhi is not None else {})})
            self.graph_store.commit_tx(tx)
        except Exception:
            self.graph_store.rollback_tx(tx)
            raise
        return promoted
