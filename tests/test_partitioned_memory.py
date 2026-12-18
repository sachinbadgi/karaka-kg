"""Tests for 2-axis partitioned storage (Sthala x Kala x Patra) and epistemic memory tiers."""

from pathlib import Path
import yaml

from karaka_kg.mapper.llm_mapper import LLMMapper
from karaka_kg.schema.models import CitationSpan, ContextPocket, TypeRegistry
from karaka_kg.store.graph_engine import build_kg
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.svts.generator import NetworkXMicroReader, SVTSGenerator
from karaka_kg.validator.citation_bridge import CorpusDocument
from karaka_kg.validator.karaka_rules import KarakaValidator


def test_context_pockets_samskara_persistence_and_decay(tmp_path: Path):
    store = InMemoryGraphStore()
    p_anupa = ContextPocket(sthala="bhu_loka/anupa", kala="kali_yuga/varsha", patra="rogi_001")
    p_jangala = ContextPocket(sthala="bhu_loka/jangala", kala="kali_yuga/grishma", patra="rogi_001")
    span = {"corpus_id": "charaka", "line_range": "1", "token_start": 0, "token_end": 0}

    g1 = build_kg(
        nodes=[
            {"id": "S_Anupa", "label": "NominalNode", "citation_span": span},
            {"id": "Rem_Ruksha", "label": "NominalNode", "citation_span": span},
        ],
        edges=[
            {
                "source": "S_Anupa",
                "target": "Rem_Ruksha",
                "rel_type": "HAS_SAMBANDHA",
                "verification_status": "VERIFIED",
                "citation_span": span,
            }
        ],
    )
    tx = store.begin_tx()
    store.merge_subgraph(tx, g1, TypeRegistry(), pocket=p_anupa, memory_tier="PRAMA")
    store.reinforce_samskara(tx, "S_Anupa", "Rem_Ruksha", delta=0.5)
    store.commit_tx(tx)

    # Scoped retrieval: anupa pocket sees the edge; jangala pocket does NOT
    anupa_sub = store.query_pocket(p_anupa)
    jangala_sub = store.query_pocket(p_jangala)
    assert anupa_sub.has_edge("S_Anupa", "Rem_Ruksha")
    assert not jangala_sub.has_edge("S_Anupa", "Rem_Ruksha")

    # SQLite persistence + salience decay
    db_file = tmp_path / "samskara.db"
    store.save_sqlite(db_file)
    restored = InMemoryGraphStore.load_sqlite(db_file)
    assert restored.graph["S_Anupa"]["Rem_Ruksha"]["salience"] == 1.5
    restored.apply_samskara_decay(factor=0.5)
    assert restored.graph["S_Anupa"]["Rem_Ruksha"]["salience"] == 0.75


def test_smrti_cue_ranked_recall_and_dharana_window():
    store = InMemoryGraphStore()
    pocket = ContextPocket(sthala="bhu_loka/anupa", kala="kali_yuga/varsha", patra="rogi_001")
    span = {"corpus_id": "charaka", "line_range": "1", "token_start": 0, "token_end": 0}
    g = build_kg(
        nodes=[
            {"id": "Root", "label": "NominalNode", "citation_span": span},
            {"id": "LowSal", "label": "NominalNode", "citation_span": span},
            {"id": "HighSal", "label": "NominalNode", "citation_span": span},
        ],
        edges=[
            {"source": "Root", "target": "LowSal", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "salience": 0.4, "citation_span": span},
            {"source": "Root", "target": "HighSal", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "salience": 2.0, "citation_span": span},
        ],
    )
    tx = store.begin_tx()
    store.merge_subgraph(tx, g, TypeRegistry(), pocket=pocket, memory_tier="PRAMA")
    store.commit_tx(tx)

    svts = SVTSGenerator(TypeRegistry(), NetworkXMicroReader(store.query_pocket(pocket)))
    task = svts.synthesize_task("T_RANK", "Root", target_hops=1, max_window=1)
    assert task.target_node_ids == {"HighSal"}


def test_dhrti_cross_clause_contradiction_guard_and_prajnaparadha_feedback():
    doc = CorpusDocument(corpus_id="gita", lines=[["rāmaḥ", "grāmam", "gacchati"]])
    sutra_index = {
        "1.4.54": {"permitted_karakas": ["KARTA"], "is_apavada": False, "numeric_order": 54},
        "1.4.49": {"permitted_karakas": ["KARMA"], "is_apavada": False, "numeric_order": 49},
    }
    dhatu_catalog = {"01.0001": {"root_iast": "gam", "transitivity": "SAKARMAKA"}}

    class _CS:
        def get_document(self, cid):
            return doc if cid == "gita" else None

        def get_variants(self, span):
            return []

    class _SV:
        def matches_inflection(self, tokens, lemma, vibhakti, vacana, linga):
            return True

    val = KarakaValidator(_CS(), sutra_index, _SV(), dhatu_catalog)
    existing_prama = {("Pred_1", "NP_1"): "KARTA"}
    edge = {
        "predicate_id": "Pred_1",
        "target_node_id": "NP_1",
        "target_np": {"lemma": "rāma", "vibhakti": "V1_PRATHAMA", "vacana": "EKAVACANA", "linga": "PUM", "purusa": "PRATHAMA_PURUSHA", "token_id": "np1"},
        "role": "KARMA",
        "sutra_ref": "1.4.49",
        "morph_confidence": 0.95,
        "citation_span": CitationSpan("gita", doc.sha256, "1", 0, 0),
        "predicate_span": CitationSpan("gita", doc.sha256, "1", 2, 2),
        "source_hash": doc.sha256,
    }
    rep = val.validate_clause_graph(
        "C_CONFLICT",
        {"dhatu_id": "01.0001", "prayoga": "KARTARI", "vacana": "EKAVACANA", "purusa": "PRATHAMA_PURUSHA"},
        [edge],
        existing_prama=existing_prama,
    )
    assert len(rep["committed_edges"]) == 0
    assert any("DHRTI_CONTRADICTION" in reason for _, reason in rep["rejected_edges"])

    # Closed-loop Prajñāparādha feedback into LLMMapper prompt
    seen_prompts = []

    def _cap(prompt: str):
        seen_prompts.append(prompt)
        return {"predicate": {}, "nominals": [], "candidate_edges": []}

    mapper = LLMMapper(transport=_cap)
    mapper.record_rejection("STAGE_5_AKARMAKA_KARMA_VIOLATION")
    mapper.map_clause({"clause_id": "C2"}, candidate_sutras=[])
    assert "STAGE_5_AKARMAKA_KARMA_VIOLATION" in seen_prompts[0]


def test_macro_yaml_has_era_and_spatial_baselines():
    macro_path = Path(__file__).resolve().parents[1] / "schemas" / "karaka_macro_v1.yaml"
    data = yaml.safe_load(macro_path.read_text(encoding="utf-8"))
    assert "Kali_Yuga_Contemporary" in data["dimensions"]["temporal_baselines"]
    assert "Bhu_Loka" in data["dimensions"]["spatial_planes"]
