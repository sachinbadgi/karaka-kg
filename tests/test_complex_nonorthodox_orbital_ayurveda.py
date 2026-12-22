"""Complex non-orthodox scenario: Orbital Microgravity Tele-Ayurveda (0G Vāta-Pitta Crisis).

Exercises all 4 context axes (Sthala x Kala x Patra x Parampara), all 7 epistemic memory stages
(Anubhava/Prama, Smrti, Dhi, Dhrti, Samskara salience/decay, Dharana/Prajna Steiner+PPR,
and Prajnaparadha audit feedback), pocket isolation vs. Earth baseline, SQLite persistence,
and downstream SVTS task synthesis.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, List

import networkx as nx

from karaka_kg.mapper.fetcher import VerifiedSourceFetcher
from karaka_kg.orchestrator.pipeline import KarakaPipelineOrchestrator
from karaka_kg.schema.models import CitationSpan, ContextPocket, TypeRegistry
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.store.graph_engine import build_kg, compute_query_coverage_subgraph
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.svts.generator import NetworkXMicroReader, SVTSGenerator
from karaka_kg.validator.citation_bridge import CorpusDocument
from karaka_kg.validator.karaka_rules import KarakaValidator


class _OrbitalCorpusStore:
    def __init__(self) -> None:
        self._docs: Dict[str, CorpusDocument] = {}

    def register_lines(self, corpus_id: str, lines: List[List[str]], sha256: str) -> None:
        self._docs[corpus_id] = CorpusDocument(corpus_id=corpus_id, lines=lines, sha256=sha256)

    def get_document(self, corpus_id: str) -> CorpusDocument | None:
        return self._docs.get(corpus_id)

    def get_variants(self, span: CitationSpan) -> List[Any]:
        return []


class _OrbitalSandhi:
    def matches_inflection(self, tokens: List[str], lemma: str, vibhakti: str, vacana: str, linga: str) -> bool:
        return len(tokens) > 0


class _OrbitalMockMapper:
    """Proposes Smrti candidates including valid orbital facts + 1 hallucinated span for Dhi/Prajnaparadha."""

    def __init__(self) -> None:
        self.avoid_errors: List[str] = []

    def record_rejection(self, reason: str) -> None:
        self.avoid_errors.append(reason)

    def map_clause(self, clause_payload: Dict[str, Any], candidate_sutras: List[Dict[str, Any]]) -> Dict[str, Any]:
        h = clause_payload["source_hash"]
        cid = "orbital_samhita_v1"
        return {
            "predicate": {
                "surface_form": "shamayati",
                "lemma": "sham",
                "dhatu_id": "04.0098",
                "lakara": "LAT",
                "prayoga": "KARTARI",
                "purusa": "PRATHAMA",
                "vacana": "EKAVACANA",
                "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 0, "token_end": 0},
            },
            "nominals": [
                {"local_ref": "n_karta", "surface_form": "flight_surgeon", "lemma": "Vaidya_Orbital", "vibhakti": "V1_PRATHAMA", "vacana": "EKAVACANA", "linga": "PUM", "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 1, "token_end": 1}},
                {"local_ref": "n_karma", "surface_form": "vata_pitta_kopa", "lemma": "VataPitta_0G", "vibhakti": "V2_DVITIYA", "vacana": "EKAVACANA", "linga": "PUM", "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 2, "token_end": 2}},
                {"local_ref": "n_karana", "surface_form": "mridu_sneha", "lemma": "MriduSneha_Gentle", "vibhakti": "V3_TRITIYA", "vacana": "EKAVACANA", "linga": "NAPUMSAKA", "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 3, "token_end": 3}},
                {"local_ref": "n_adhikarana", "surface_form": "orbital_0g", "lemma": "Antariksa_0G", "vibhakti": "V7_SAPTAMI", "vacana": "EKAVACANA", "linga": "NAPUMSAKA", "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 4, "token_end": 4}},
                {"local_ref": "n_hallucinated", "surface_form": "vamana_0g", "lemma": "Hallucinated_Vamana", "vibhakti": "V3_TRITIYA", "vacana": "EKAVACANA", "linga": "NAPUMSAKA", "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 99, "token_end": 99}},
            ],
            "candidate_edges": [
                {"target_local_ref": "n_karta", "role": "KARTA", "sutra_ref": "1.4.54", "morph_confidence": 0.96},
                {"target_local_ref": "n_karma", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.94},
                {"target_local_ref": "n_karana", "role": "KARANA", "sutra_ref": "1.4.42", "morph_confidence": 0.92},
                {"target_local_ref": "n_adhikarana", "role": "ADHIKARANA", "sutra_ref": "1.4.45", "morph_confidence": 0.91},
                {"target_local_ref": "n_hallucinated", "role": "KARANA", "sutra_ref": "1.4.42", "morph_confidence": 0.85},
            ],
        }


def test_complex_nonorthodox_orbital_ayurveda_full_lifecycle(tmp_path: Path) -> None:
    g_macro = TypeRegistry()
    sutra_index = {
        "1.4.54": {"permitted_karakas": ["KARTA"], "is_apavada": False, "numeric_order": 54},
        "1.4.49": {"permitted_karakas": ["KARMA"], "is_apavada": False, "numeric_order": 49},
        "1.4.42": {"permitted_karakas": ["KARANA"], "is_apavada": False, "numeric_order": 42},
        "1.4.45": {"permitted_karakas": ["ADHIKARANA"], "is_apavada": False, "numeric_order": 45},
    }
    dhatu_catalog = {"04.0098": {"root_iast": "sham", "transitivity": "SAKARMAKA"}}
    store = InMemoryGraphStore()
    corpus = _OrbitalCorpusStore()
    val = KarakaValidator(corpus, sutra_index, _OrbitalSandhi(), dhatu_catalog)
    reg = NodeRegistry(sutra_index, dhatu_catalog)
    mapper = _OrbitalMockMapper()
    orch = KarakaPipelineOrchestrator(mapper, reg, val, store)

    # 1. Earth baseline pocket (Earth gravity allows classical Vamana/Dinacharya)
    earth_pocket = ContextPocket(
        sthala="bhu_loka/earth_clinic",
        kala="kali_yuga/contemporary/hemanta_rtu",
        patra="healthy_earth_adult",
        parampara="classical_earth_samhita",
    )
    span = {"corpus_id": "orbital_samhita_v1", "line_range": "1", "token_start": 0, "token_end": 0}
    tx_earth = store.begin_tx()
    store.merge_subgraph(
        tx_earth,
        build_kg(
            nodes=[
                {"id": "Earth_Dinacharya", "label": "NominalNode", "lemma": "Solar24hDinacharya", "citation_span": span},
                {"id": "Earth_Vamana_Valid", "label": "NominalNode", "lemma": "ClassicalVamana", "citation_span": span},
            ],
            edges=[
                {"source": "Earth_Dinacharya", "target": "Earth_Vamana_Valid", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span}
            ],
        ),
        g_macro,
        pocket=earth_pocket,
        memory_tier="PRAMA",
    )
    store.commit_tx(tx_earth)

    # 2. Orbital non-orthodox pocket: 0G + 90-min orbit + radiation/bone-loss history + flight-surgeon protocol
    orbital_pocket = ContextPocket(
        sthala="antariksa/orbital_habitat",
        kala="kali_yuga/contemporary/90min_orbit_desync",
        patra="astronaut_pitta_vata_post_radiation",
        parampara="orbital_flight_surgeon_protocol",
    )
    # Verify Earth norms do not leak into orbital pocket
    assert store.query_pocket(orbital_pocket).number_of_edges() == 0

    # 3. On-demand ingestion (Anubhava -> Smrti -> Dhi -> Prama + Prajnaparadha rejection)
    raw_text = "shamayati flight_surgeon vata_pitta_kopa mridu_sneha orbital_0g"
    fetcher = VerifiedSourceFetcher(transport=lambda _u: raw_text)
    on_demand = orch.answer_on_demand(
        clause_id="ORBITAL_0G_CRISIS",
        pocket=orbital_pocket,
        fetcher=fetcher,
        source_url="https://carakasamhitaonline.com/orbital_0g",
        corpus_id="orbital_samhita_v1",
        candidate_sutras=[],
    )
    assert on_demand["fetched_on_demand"] is True
    assert on_demand["edge_count"] == 4  # 4 valid karaka edges committed; hallucinated vamana_0g rejected
    assert len(store.audit_log) == 1
    assert "Hallucinated_Vamana" in str(store.audit_log[0])

    # 4. Dhrti contradiction guard: conflicting KARTA override must be rejected
    pred_id = next(n for n, d in store.query_pocket(orbital_pocket).nodes(data=True) if d.get("label") == "PredicateNode")
    dhrti_report = val.validate_clause_graph(
        clause_id="ORBITAL_DHRT_CONFLICT",
        predicate={"prayoga": "KARTARI", "vacana": "EKAVACANA", "purusa": "PRATHAMA"},
        candidate_edges=[{
            "predicate_id": pred_id,
            "target_node_id": "Vaidya_Orbital",
            "target_np": {"token_id": "n_conflict", "vibhakti": "V2_DVITIYA", "vacana": "EKAVACANA", "purusa": "PRATHAMA", "linga": "PUM", "surface_form": "shamayati", "lemma": "sham"},
            "role": "KARMA",
            "sutra_ref": "1.4.49",
            "citation_span": CitationSpan("orbital_samhita_v1", hashlib.sha256(raw_text.encode()).hexdigest(), "1", 0, 0),
            "predicate_span": CitationSpan("orbital_samhita_v1", hashlib.sha256(raw_text.encode()).hexdigest(), "1", 0, 0),
            "source_hash": hashlib.sha256(raw_text.encode()).hexdigest(),
            "morph_confidence": 0.90,
        }],
        existing_prama={(pred_id, "Vaidya_Orbital"): "KARTA"},
    )
    assert len(dhrti_report["committed_edges"]) == 0
    assert any("DHRT" in reason or "CONFLICT" in reason or "DHRTI" in reason for _, reason in dhrti_report["rejected_edges"])
    mapper.record_rejection(dhrti_report["rejected_edges"][0][1])
    assert any("G2_CITATION_FAILED" in e for e in mapper.avoid_errors)
    assert any("DHRTI_CONTRADICTION_KARTA" in e for e in mapper.avoid_errors)

    # 5. Enrich multi-level Sthala (internal body locus), Kala (macro bala_scale=0.50), Patra history, & Parampara guard
    tx_ctx = store.begin_tx()
    store.merge_subgraph(
        tx_ctx,
        build_kg(
            nodes=[
                {"id": pred_id, "label": "PredicateNode", "lemma": "sham", "citation_span": span},
                {"id": "Sthala_Majja_Srotas", "label": "NominalNode", "lemma": "MajjaDhatu_Manovaha", "citation_span": span},
                {"id": "Kala_Gentle_Bala05", "label": "NominalNode", "lemma": "KaliYuga_BalaScale_0.50", "citation_span": span},
                {"id": "Patra_Radiation_History", "label": "NominalNode", "lemma": "PriorRadiation_BoneLoss", "citation_span": span},
                {"id": "Parampara_ZeroG_NoVamana", "label": "NominalNode", "lemma": "ZeroG_NoVamana_ShamanaOnly", "citation_span": span},
            ],
            edges=[
                {"source": pred_id, "target": "Sthala_Majja_Srotas", "rel_type": "HAS_KARAKA", "role": "ADHIKARANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": pred_id, "target": "Kala_Gentle_Bala05", "rel_type": "HAS_KARAKA", "role": "ADHIKARANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": pred_id, "target": "Patra_Radiation_History", "rel_type": "HAS_KARAKA", "role": "APADANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": pred_id, "target": "Parampara_ZeroG_NoVamana", "rel_type": "HAS_KARAKA", "role": "KARANA", "verification_status": "VERIFIED", "citation_span": span},
            ],
        ),
        g_macro,
        pocket=orbital_pocket,
        memory_tier="PRAMA",
    )
    # Samskara: decay Earth Dinacharya first, then reinforce life-critical 0G safety & radiation guard
    store.apply_samskara_decay(factor=0.5)
    assert store.graph["Earth_Dinacharya"]["Earth_Vamana_Valid"]["salience"] == 0.5
    new_sal = store.reinforce_samskara(tx_ctx, pred_id, "Parampara_ZeroG_NoVamana", delta=1.5)
    assert new_sal == 2.0
    store.commit_tx(tx_ctx)

    # 6. Dharana + Prajna: Steiner Tree + Personalized PageRank coverage across ALL 4 axes in orbital pocket
    orbital_sub = store.query_pocket(orbital_pocket)
    cov = compute_query_coverage_subgraph(
        orbital_sub,
        [pred_id, "Sthala_Majja_Srotas", "Kala_Gentle_Bala05", "Patra_Radiation_History", "Parampara_ZeroG_NoVamana"],
        top_k=10,
    )
    assert cov["is_unified"] is True
    assert cov["coverage_ratio"] == 1.0
    assert cov["steiner_edge_count"] >= 4
    assert "Earth_Vamana_Valid" not in orbital_sub

    # 7. SQLite round-trip persistence + SVTS synthesis
    db_file = tmp_path / "orbital_samskara.db"
    store.save_sqlite(db_file)
    reloaded = InMemoryGraphStore.load_sqlite(db_file)
    assert reloaded.graph[pred_id]["Parampara_ZeroG_NoVamana"]["salience"] == 2.0
    assert reloaded.query_pocket(orbital_pocket).number_of_edges() == 8

    svts = SVTSGenerator(g_macro, NetworkXMicroReader(reloaded.query_pocket(orbital_pocket)))
    task = svts.synthesize_task("SVTS_ORBITAL_0G", pred_id, target_hops=1)
    assert len(task.target_node_ids) >= 1
