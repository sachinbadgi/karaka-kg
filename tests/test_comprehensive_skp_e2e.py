"""Comprehensive E2E validation touching all karaka-kg layers, 2-axis pockets, and memory tiers."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List
import yaml

from karaka_kg.eog.reward import EoGRewardCalculator
from karaka_kg.mapper.llm_mapper import LLMMapper
from karaka_kg.orchestrator.pipeline import KarakaPipelineOrchestrator
from karaka_kg.schema.models import CitationSpan, ContextPocket, TypeRegistry
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.store.graph_engine import build_kg
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.svts.generator import NetworkXMicroReader, SVTSGenerator
from karaka_kg.svts.spec_emitter import emit_svts_specs
from karaka_kg.validator.citation_bridge import CorpusDocument
from karaka_kg.validator.karaka_rules import KarakaValidator


class _CorpusStore:
    def __init__(self, docs: Dict[str, CorpusDocument]) -> None:
        self._docs = docs

    def get_document(self, corpus_id: str):
        return self._docs.get(corpus_id)

    def get_variants(self, span: CitationSpan):
        return []


class _SandhiVerifier:
    def matches_inflection(self, tokens: List[str], lemma: str, vibhakti: str, vacana: str, linga: str) -> bool:
        return bool(tokens) and bool(lemma)


def test_comprehensive_karaka_skp_and_memory_lifecycle(tmp_path: Path):
    # 1. Load G_macro baselines (Kali_Yuga_Contemporary + Bhu_Loka)
    macro_cfg = yaml.safe_load((Path(__file__).resolve().parents[1] / "schemas" / "karaka_macro_v1.yaml").read_text("utf-8"))
    assert macro_cfg["dimensions"]["temporal_baselines"]["Kali_Yuga_Contemporary"]["dosage_mode"] == "gentle"
    g_macro = TypeRegistry()

    doc = CorpusDocument(
        corpus_id="charaka_skp",
        lines=[["vaidyaḥ", "varṣāsu", "ānūpe", "prāṇavahe", "rogiṇam", "oṣadhena", "cikitsati"]],
    )
    sutra_index = {
        "1.4.54": {"permitted_karakas": ["KARTA"], "is_apavada": False, "numeric_order": 54},
        "1.4.45": {"permitted_karakas": ["ADHIKARANA"], "is_apavada": False, "numeric_order": 45},
        "1.4.49": {"permitted_karakas": ["KARMA"], "is_apavada": False, "numeric_order": 49},
        "1.4.42": {"permitted_karakas": ["KARANA"], "is_apavada": False, "numeric_order": 42},
        "2.3.12": {"permitted_karakas": ["KARMA"], "is_apavada": True, "numeric_order": 200, "allows_intransitive_karma": True},
    }
    dhatu_catalog = {
        "01.1001": {"root_iast": "kit", "transitivity": "SAKARMAKA"},
        "02.0059": {"root_iast": "svap", "transitivity": "AKARMAKA"},
    }

    # 2. Propose (with repair_clause) -> Validate (G1-G6, I1-I5) -> Commit
    prompts_seen: List[str] = []
    call_count = {"n": 0}

    def fake_llm(prompt: str):
        prompts_seen.append(prompt)
        call_count["n"] += 1
        if call_count["n"] == 1:
            return {"bad_shape": True}  # triggers bounded repair_clause()
        return {
            "predicate": {
                "surface_form": "cikitsati", "lemma": "kit", "dhatu_id": "01.1001",
                "lakara": "LAT", "prayoga": "KARTARI", "purusa": "PRATHAMA_PURUSHA", "vacana": "EKAVACANA",
                "citation_span": {"corpus_id": "charaka_skp", "source_hash": doc.sha256, "line_range": "1", "start_idx": 6, "end_idx": 6},
            },
            "nominals": [
                {"local_ref": "np_vaidya", "surface_form": "vaidyaḥ", "lemma": "vaidya", "vibhakti": "V1_PRATHAMA", "vacana": "EKAVACANA", "linga": "PUM", "purusa": "PRATHAMA_PURUSHA", "citation_span": {"corpus_id": "charaka_skp", "source_hash": doc.sha256, "line_range": "1", "token_start": 0, "token_end": 0}},
                {"local_ref": "np_kala", "surface_form": "varṣāsu", "lemma": "varṣā", "vibhakti": "V7_SAPTAMI", "vacana": "BAHUVACANA", "linga": "STRI", "citation_span": {"corpus_id": "charaka_skp", "source_hash": doc.sha256, "line_range": "1", "token_start": 1, "token_end": 1}},
                {"local_ref": "np_bhumi", "surface_form": "ānūpe", "lemma": "ānūpa", "vibhakti": "V7_SAPTAMI", "vacana": "EKAVACANA", "linga": "PUM", "citation_span": {"corpus_id": "charaka_skp", "source_hash": doc.sha256, "line_range": "1", "token_start": 2, "token_end": 2}},
                {"local_ref": "np_deha", "surface_form": "prāṇavahe", "lemma": "prāṇavaha", "vibhakti": "V7_SAPTAMI", "vacana": "EKAVACANA", "linga": "NAPUMSAKA", "citation_span": {"corpus_id": "charaka_skp", "source_hash": doc.sha256, "line_range": "1", "token_start": 3, "token_end": 3}},
                {"local_ref": "np_patra", "surface_form": "rogiṇam", "lemma": "rogin", "vibhakti": "V2_DVITIYA", "vacana": "EKAVACANA", "linga": "PUM", "citation_span": {"corpus_id": "charaka_skp", "source_hash": doc.sha256, "line_range": "1", "token_start": 4, "token_end": 4}},
                {"local_ref": "np_karana", "surface_form": "oṣadhena", "lemma": "oṣadha", "vibhakti": "V3_TRITIYA", "vacana": "EKAVACANA", "linga": "NAPUMSAKA", "citation_span": {"corpus_id": "charaka_skp", "source_hash": doc.sha256, "line_range": "1", "token_start": 5, "token_end": 5}},
            ],
            "candidate_edges": [
                {"target_local_ref": "np_vaidya", "role": "KARTA", "sutra_ref": "1.4.54", "morph_confidence": 0.96},
                {"target_local_ref": "np_kala", "role": "ADHIKARANA", "sutra_ref": "1.4.45", "morph_confidence": 0.94},
                {"target_local_ref": "np_bhumi", "role": "ADHIKARANA", "sutra_ref": "1.4.45", "morph_confidence": 0.95},
                {"target_local_ref": "np_deha", "role": "ADHIKARANA", "sutra_ref": "1.4.45", "morph_confidence": 0.93},
                {"target_local_ref": "np_patra", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.90},
                {"target_local_ref": "np_patra", "role": "KARMA", "sutra_ref": "2.3.12", "morph_confidence": 0.92},  # apavada preempts 1.4.49
                {"target_local_ref": "np_karana", "role": "KARANA", "sutra_ref": "1.4.42", "morph_confidence": 0.95},
            ],
        }

    reg = NodeRegistry(sutra_index, dhatu_catalog)
    val = KarakaValidator(_CorpusStore({"charaka_skp": doc}), sutra_index, _SandhiVerifier(), dhatu_catalog)
    store = InMemoryGraphStore()
    mapper = LLMMapper(transport=fake_llm)
    orch = KarakaPipelineOrchestrator(mapper, reg, val, store)

    res = orch.process_clause({"clause_id": "SKP_FULL_01"}, candidate_sutras=[])
    assert res["committed_edge_count"] == 6
    assert res["rejected_edge_count"] == 1  # 1.4.49 preempted by 2.3.12

    # 3. Anti-Hallucination + Dhṛti Contradiction Guard + Prajñāparādha Closed-Loop Feedback
    pred_id = next(n for n, d in store.graph.nodes(data=True) if d.get("label") == "PredicateNode")
    vaidya_id = next(n for n, d in store.graph.nodes(data=True) if d.get("lemma") == "vaidya")
    conflict_edge = {
        "predicate_id": pred_id,
        "target_node_id": vaidya_id,
        "target_np": {"lemma": "vaidya", "vibhakti": "V1_PRATHAMA", "vacana": "EKAVACANA", "linga": "PUM", "purusa": "PRATHAMA_PURUSHA", "token_id": "np_vaidya"},
        "role": "KARMA",
        "sutra_ref": "1.4.49",
        "morph_confidence": 0.95,
        "citation_span": CitationSpan("charaka_skp", doc.sha256, "1", 0, 0),
        "predicate_span": CitationSpan("charaka_skp", doc.sha256, "1", 6, 6),
        "source_hash": doc.sha256,
    }
    dhrti_rep = val.validate_clause_graph(
        "C_DHRTI",
        {"dhatu_id": "01.1001", "prayoga": "KARTARI", "vacana": "EKAVACANA", "purusa": "PRATHAMA_PURUSHA"},
        [conflict_edge],
        existing_prama={(pred_id, vaidya_id): "KARTA"},
    )
    assert dhrti_rep["committed_edges"] == []
    assert any("DHRTI_CONTRADICTION_KARTA" in reason for _, reason in dhrti_rep["rejected_edges"])
    mapper.record_rejection("DHRTI_CONTRADICTION_KARTA")
    mapper.map_clause({"clause_id": "C_NEXT"}, candidate_sutras=[])
    assert "DHRTI_CONTRADICTION_KARTA" in prompts_seen[-1]

    # 4. 2-Axis Pocket Isolation + SQLite Saṁskāra Persistence & Decay
    pocket_anupa = ContextPocket(sthala="bhu_loka/anupa", kala="kali_yuga/varsha", patra="rogi_001")
    pocket_jangala = ContextPocket(sthala="bhu_loka/jangala", kala="kali_yuga/grishma", patra="rogi_001")
    span_d = {"corpus_id": "charaka_skp", "line_range": "1", "token_start": 0, "token_end": 0}

    g_anupa = build_kg(
        nodes=[
            {"id": "S_Anupa", "label": "NominalNode", "citation_span": span_d},
            {"id": "K_Varsha", "label": "NominalNode", "citation_span": span_d},
            {"id": "Rem_RukshaUshna", "label": "NominalNode", "citation_span": span_d},
            {"id": "Rem_Mild", "label": "NominalNode", "citation_span": span_d},
        ],
        edges=[
            {"source": "S_Anupa", "target": "K_Varsha", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "salience": 1.0, "citation_span": span_d},
            {"source": "K_Varsha", "target": "Rem_RukshaUshna", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "salience": 2.0, "citation_span": span_d},
            {"source": "K_Varsha", "target": "Rem_Mild", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "salience": 0.5, "citation_span": span_d},
        ],
    )
    g_jangala = build_kg(
        nodes=[
            {"id": "S_Jangala", "label": "NominalNode", "citation_span": span_d},
            {"id": "Rem_ShitaSnigdha", "label": "NominalNode", "citation_span": span_d},
        ],
        edges=[
            {"source": "S_Jangala", "target": "Rem_ShitaSnigdha", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "salience": 1.0, "citation_span": span_d},
        ],
    )

    tx = store.begin_tx()
    store.merge_subgraph(tx, g_anupa, g_macro, pocket=pocket_anupa, memory_tier="PRAMA")
    store.merge_subgraph(tx, g_jangala, g_macro, pocket=pocket_jangala, memory_tier="PRAMA")
    store.reinforce_samskara(tx, "K_Varsha", "Rem_RukshaUshna", delta=1.0)
    store.commit_tx(tx)

    db_path = tmp_path / "karaka_skp.db"
    store.save_sqlite(db_path)
    reloaded = InMemoryGraphStore.load_sqlite(db_path)
    assert reloaded.graph["K_Varsha"]["Rem_RukshaUshna"]["salience"] == 3.0
    reloaded.apply_samskara_decay(factor=0.5)
    assert reloaded.graph["K_Varsha"]["Rem_RukshaUshna"]["salience"] == 1.5

    # 5. Scoped Retrieval (Dhāraṇā) + SVTS + EoG Reward + Downstream Spec Bridge
    sub_anupa = reloaded.query_pocket(pocket_anupa, memory_tier="PRAMA")
    assert not sub_anupa.has_node("S_Jangala")

    svts = SVTSGenerator(g_macro, NetworkXMicroReader(sub_anupa))
    task = svts.synthesize_task("T_SKP", "S_Anupa", target_hops=2, max_window=1)
    assert task.hop_count == 2
    assert task.target_node_ids == {"Rem_RukshaUshna"}

    reward = EoGRewardCalculator().compute_reward(task, {"Rem_RukshaUshna"}, valid_hop_ratio=1.0, citation_verified=True, num_steps=2)
    assert reward == 1.0

    specs = emit_svts_specs(reloaded.query_pocket(ContextPocket()), domain="AyurvedaSKPE2E")
    assert len(specs["what"]["bindings"]) >= 6
