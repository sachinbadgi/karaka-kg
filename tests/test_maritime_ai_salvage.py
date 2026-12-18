"""Complex boundary scenario 2: Autonomous Maritime Salvage & AI Cargo Jettison.

Tests Pāṇinian KARTA vs. KARANA agency (1.4.54 vs 1.4.42), cross-epoch pocket isolation
(cyclone_emergency_window vs post_incident_audit_epoch), longitudinal ignored-warning history,
Dhṛti / Prajñāparādha rejection of ForceMajeure_Exoneration, Saṁskāra reinforcement,
and unified Steiner Tree + Personalized PageRank coverage across all 4 axes.
"""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List

from karaka_kg.mapper.fetcher import VerifiedSourceFetcher
from karaka_kg.orchestrator.pipeline import KarakaPipelineOrchestrator
from karaka_kg.schema.models import CitationSpan, ContextPocket, TypeRegistry
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.store.graph_engine import build_kg, compute_query_coverage_subgraph
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.validator.citation_bridge import CorpusDocument
from karaka_kg.validator.karaka_rules import KarakaValidator


class _MaritimeCorpusStore:
    def __init__(self) -> None:
        self._docs: Dict[str, CorpusDocument] = {}

    def register_lines(self, corpus_id: str, lines: List[List[str]], sha256: str) -> None:
        self._docs[corpus_id] = CorpusDocument(corpus_id=corpus_id, lines=lines, sha256=sha256)

    def get_document(self, corpus_id: str) -> CorpusDocument | None:
        return self._docs.get(corpus_id)

    def get_variants(self, span: CitationSpan) -> List[Any]:
        return []


class _MaritimeSandhi:
    def matches_inflection(self, tokens: List[str], lemma: str, vibhakti: str, vacana: str, linga: str) -> bool:
        return len(tokens) > 0


class _MaritimeMockMapper:
    """Proposes valid salvage kāraka edges plus a hallucinated ForceMajeure_Exoneration span."""

    def map_clause(self, clause_payload: Dict[str, Any], candidate_sutras: List[Dict[str, Any]]) -> Dict[str, Any]:
        h = clause_payload["source_hash"]
        cid = "maritime_admiralty_v1"
        return {
            "predicate": {
                "surface_form": "tyajati",
                "lemma": "tyaj",
                "dhatu_id": "01.1035",
                "lakara": "LAT",
                "prayoga": "KARTARI",
                "purusa": "PRATHAMA",
                "vacana": "EKAVACANA",
                "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 0, "token_end": 0},
            },
            "nominals": [
                {"local_ref": "n_karta", "surface_form": "fleet_operator", "lemma": "FleetOperator", "vibhakti": "V1_PRATHAMA", "vacana": "EKAVACANA", "linga": "PUM", "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 1, "token_end": 1}},
                {"local_ref": "n_karma", "surface_form": "containers", "lemma": "HazardousContainers", "vibhakti": "V2_DVITIYA", "vacana": "EKAVACANA", "linga": "NAPUMSAKA", "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 2, "token_end": 2}},
                {"local_ref": "n_karana", "surface_form": "nav_ai", "lemma": "AutonomousNavAI", "vibhakti": "V3_TRITIYA", "vacana": "EKAVACANA", "linga": "NAPUMSAKA", "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 3, "token_end": 3}},
                {"local_ref": "n_adhikarana", "surface_form": "high_seas", "lemma": "InternationalWaters", "vibhakti": "V7_SAPTAMI", "vacana": "EKAVACANA", "linga": "NAPUMSAKA", "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 4, "token_end": 4}},
                {"local_ref": "n_hallucinated", "surface_form": "force_majeure", "lemma": "ForceMajeure_Exoneration", "vibhakti": "V5_PANCAMI", "vacana": "EKAVACANA", "linga": "NAPUMSAKA", "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 99, "token_end": 99}},
            ],
            "candidate_edges": [
                {"target_local_ref": "n_karta", "role": "KARTA", "sutra_ref": "1.4.54", "morph_confidence": 0.96},
                {"target_local_ref": "n_karma", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.94},
                {"target_local_ref": "n_karana", "role": "KARANA", "sutra_ref": "1.4.42", "morph_confidence": 0.93},
                {"target_local_ref": "n_adhikarana", "role": "ADHIKARANA", "sutra_ref": "1.4.45", "morph_confidence": 0.91},
                {"target_local_ref": "n_hallucinated", "role": "APADANA", "sutra_ref": "1.4.24", "morph_confidence": 0.80},
            ],
        }


def test_maritime_ai_salvage_agency_and_epoch_isolation() -> None:
    g_macro = TypeRegistry()
    sutra_index = {
        "1.4.54": {"permitted_karakas": ["KARTA"], "is_apavada": False, "numeric_order": 54},
        "1.4.49": {"permitted_karakas": ["KARMA"], "is_apavada": False, "numeric_order": 49},
        "1.4.42": {"permitted_karakas": ["KARANA"], "is_apavada": False, "numeric_order": 42},
        "1.4.45": {"permitted_karakas": ["ADHIKARANA"], "is_apavada": False, "numeric_order": 45},
        "1.4.24": {"permitted_karakas": ["APADANA"], "is_apavada": False, "numeric_order": 24},
    }
    dhatu_catalog = {"01.1035": {"root_iast": "tyaj", "transitivity": "SAKARMAKA"}}
    store = InMemoryGraphStore()
    corpus = _MaritimeCorpusStore()
    val = KarakaValidator(corpus, sutra_index, _MaritimeSandhi(), dhatu_catalog)
    reg = NodeRegistry(sutra_index, dhatu_catalog)
    orch = KarakaPipelineOrchestrator(_MaritimeMockMapper(), reg, val, store)

    storm_pocket = ContextPocket(
        sthala="samudra/international_waters",
        kala="cyclone_emergency_window",
        patra="fleet_operator_and_nav_ai",
        parampara="admiralty_general_average",
    )
    audit_pocket = ContextPocket(
        sthala="bhu_loka/territorial_port_mumbai",
        kala="post_incident_audit_epoch",
        patra="fleet_operator_with_ignored_warning",
        parampara="autonomous_ai_strict_liability",
    )

    raw_text = "tyajati fleet_operator containers nav_ai high_seas"
    fetcher = VerifiedSourceFetcher(transport=lambda _u: raw_text)
    storm_res = orch.answer_on_demand(
        clause_id="MARITIME_CYCLONE_JETTISON",
        pocket=storm_pocket,
        fetcher=fetcher,
        source_url="https://sanskritlibrary.org/maritime_salvage",
        corpus_id="maritime_admiralty_v1",
        candidate_sutras=[],
    )
    assert storm_res["edge_count"] == 4
    assert len(store.audit_log) == 1
    assert "ForceMajeure_Exoneration" in str(store.audit_log[0])

    # Verify storm pocket does not leak into post-incident audit pocket
    assert store.query_pocket(audit_pocket).number_of_edges() == 0

    # Dhṛti guard: AI cannot be reassigned as independent KARTA when already bound as KARANA
    pred_id = next(n for n, d in store.query_pocket(storm_pocket).nodes(data=True) if d.get("label") == "PredicateNode")
    dhrti_ai = val.validate_clause_graph(
        clause_id="MARITIME_AI_AGENCY_TRAP",
        predicate={"prayoga": "KARTARI", "vacana": "EKAVACANA", "purusa": "PRATHAMA"},
        candidate_edges=[{
            "predicate_id": pred_id,
            "target_node_id": "AutonomousNavAI",
            "target_np": {"token_id": "n_ai", "vibhakti": "V1_PRATHAMA", "vacana": "EKAVACANA", "purusa": "PRATHAMA", "linga": "NAPUMSAKA", "surface_form": "nav_ai", "lemma": "AutonomousNavAI"},
            "role": "KARTA",
            "sutra_ref": "1.4.54",
            "citation_span": CitationSpan("maritime_admiralty_v1", hashlib.sha256(raw_text.encode()).hexdigest(), "1", 0, 0),
            "predicate_span": CitationSpan("maritime_admiralty_v1", hashlib.sha256(raw_text.encode()).hexdigest(), "1", 0, 0),
            "source_hash": hashlib.sha256(raw_text.encode()).hexdigest(),
            "morph_confidence": 0.90,
        }],
        existing_prama={(pred_id, "AutonomousNavAI"): "KARANA"},
    )
    assert len(dhrti_ai["committed_edges"]) == 0
    assert any("DHRTI_CONTRADICTION_KARANA" in r for _, r in dhrti_ai["rejected_edges"])

    # Populate post-incident audit pocket with longitudinal ignored-warning history & strict liability
    span = {"corpus_id": "maritime_admiralty_v1", "line_range": "1", "token_start": 0, "token_end": 0}
    tx = store.begin_tx()
    store.merge_subgraph(
        tx,
        build_kg(
            nodes=[
                {"id": "Pred_Liability_Audit", "label": "PredicateNode", "lemma": "dayate", "citation_span": span},
                {"id": "Sthala_Mumbai_Admiralty", "label": "NominalNode", "lemma": "PortMumbai_Admiralty", "citation_span": span},
                {"id": "Sthala_Nav_Core", "label": "NominalNode", "lemma": "Vessel_Nav_Core", "citation_span": span},
                {"id": "Kala_Post_Incident", "label": "NominalNode", "lemma": "PostIncidentAuditEpoch", "citation_span": span},
                {"id": "Patra_Ignored_Warning_48h", "label": "NominalNode", "lemma": "PriorHullStressWarning48h", "citation_span": span},
                {"id": "Parampara_Strict_Liability", "label": "NominalNode", "lemma": "OperatorStrictLiability", "citation_span": span},
            ],
            edges=[
                {"source": "Pred_Liability_Audit", "target": "Sthala_Mumbai_Admiralty", "rel_type": "HAS_KARAKA", "role": "ADHIKARANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Pred_Liability_Audit", "target": "Sthala_Nav_Core", "rel_type": "HAS_KARAKA", "role": "ADHIKARANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Pred_Liability_Audit", "target": "Kala_Post_Incident", "rel_type": "HAS_KARAKA", "role": "ADHIKARANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Pred_Liability_Audit", "target": "Patra_Ignored_Warning_48h", "rel_type": "HAS_KARAKA", "role": "APADANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Pred_Liability_Audit", "target": "Parampara_Strict_Liability", "rel_type": "HAS_KARAKA", "role": "KARANA", "verification_status": "VERIFIED", "citation_span": span},
            ],
        ),
        g_macro,
        pocket=audit_pocket,
        memory_tier="PRAMA",
    )
    assert store.reinforce_samskara(tx, "Pred_Liability_Audit", "Patra_Ignored_Warning_48h", delta=1.0) == 2.0
    store.commit_tx(tx)

    audit_sub = store.query_pocket(audit_pocket)
    assert audit_sub.number_of_nodes() == 6
    assert audit_sub.number_of_edges() == 5
    cov = compute_query_coverage_subgraph(
        audit_sub,
        ["Pred_Liability_Audit", "Sthala_Mumbai_Admiralty", "Sthala_Nav_Core", "Kala_Post_Incident", "Patra_Ignored_Warning_48h", "Parampara_Strict_Liability"],
        top_k=10,
    )
    assert cov["is_unified"] is True
    assert cov["coverage_ratio"] == 1.0
