"""Layer 3b: Propose -> Verify -> Commit -> SVTS orchestrator."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Protocol, Tuple

from karaka_kg.schema.models import CitationSpan, RegisteredNode
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.svts.generator import SVTSGenerator, SVTSTask
from karaka_kg.validator.karaka_rules import KarakaValidator


class LLMMapperProtocol(Protocol):
    def map_clause(self, clause_payload: Dict[str, Any], candidate_sutras: List[Dict[str, Any]]) -> Dict[str, Any]: ...


class GraphStoreProtocol(Protocol):
    def begin_tx(self) -> Any: ...
    def upsert_node(self, tx: Any, node: RegisteredNode) -> None: ...
    def upsert_edge(self, tx: Any, edge_type: str, src_id: str, dst_id: str, props: Dict[str, Any]) -> None: ...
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

    def process_clause(self, clause_payload: Dict[str, Any], candidate_sutras: List[Dict[str, Any]]) -> Dict[str, Any]:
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
        for np_spec in raw["nominals"]:
            np_span = CitationSpan.from_dict(np_spec["citation_span"])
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
                    "citation_span": CitationSpan.from_dict(target_node.properties["citation_span"]),
                    "predicate_span": pred_span,
                    "source_hash": pred_span.source_hash,
                }
            )

        report = self.validator.validate_clause_graph(
            clause_id=clause_payload["clause_id"],
            predicate={**pred_node.properties, "linga": pred_spec.get("linga")},
            candidate_edges=staged_edges,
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
                self.graph_store.upsert_node(tx, node)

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
                )

            if report["rejected_edges"]:
                self.graph_store.write_audit_log(tx, clause_payload["clause_id"], report["rejected_edges"])

            tx_id = self.graph_store.commit_tx(tx)
            svts_tasks: List[SVTSTask] = []
            if self.svts_generator is not None and report["committed_edges"]:
                svts_tasks.append(self.svts_generator.synthesize_task(f"SVTS_{tx_id}", pred_node.node_id, target_hops=2))
            return {
                "tx_id": tx_id,
                "committed_edge_count": len(report["committed_edges"]),
                "rejected_edge_count": len(report["rejected_edges"]),
                "svts_tasks": svts_tasks,
            }
        except Exception:
            self.graph_store.rollback_tx(tx)
            raise
