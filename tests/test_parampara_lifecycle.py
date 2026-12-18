"""Simulates generational Parampara knowledge transfer, decay, and Dhrti preservation."""

from __future__ import annotations

from pathlib import Path

from karaka_kg.schema.models import CitationSpan, ContextPocket, TypeRegistry
from karaka_kg.store.graph_engine import build_kg
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.svts.generator import NetworkXMicroReader, SVTSGenerator
from karaka_kg.validator.citation_bridge import CorpusDocument
from karaka_kg.validator.karaka_rules import KarakaValidator


def test_parampara_generational_transfer_decay_and_dhrti(tmp_path: Path):
    g_macro = TypeRegistry()
    db_file = tmp_path / "parampara.db"
    span = {"corpus_id": "charaka", "line_range": "1", "token_start": 0, "token_end": 0}

    # Generation 1: Promote verified knowledge into the societal Parampara pocket
    societal_pocket = ContextPocket(sthala="bhu_loka/anupa", kala="kali_yuga/varsha", patra="society")
    store = InMemoryGraphStore()
    g_gen1 = build_kg(
        nodes=[
            {"id": "S_Anupa", "label": "NominalNode", "citation_span": span},
            {"id": "Rem_RukshaUshna", "label": "NominalNode", "citation_span": span},
            {"id": "Rem_Legacy", "label": "NominalNode", "citation_span": span},
        ],
        edges=[
            {"source": "S_Anupa", "target": "Rem_RukshaUshna", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "salience": 1.0, "citation_span": span},
            {"source": "S_Anupa", "target": "Rem_Legacy", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "salience": 1.0, "citation_span": span},
        ],
    )
    tx = store.begin_tx()
    store.merge_subgraph(tx, g_gen1, g_macro, pocket=societal_pocket, memory_tier="PRAMA")
    store.commit_tx(tx)
    store.save_sqlite(db_file)

    # Generations 2 & 3: Reload from SQLite; actively used practice is reinforced while unused practice decays
    for _ in range(2):
        gen_store = InMemoryGraphStore.load_sqlite(db_file)
        tx = gen_store.begin_tx()
        gen_store.reinforce_samskara(tx, "S_Anupa", "Rem_RukshaUshna", delta=0.8)
        gen_store.apply_samskara_decay(factor=0.7)
        gen_store.commit_tx(tx)
        gen_store.save_sqlite(db_file)

    # Generation 4: Retrieve living Parampara truth via SVTSGenerator (bounded window=1)
    gen4_store = InMemoryGraphStore.load_sqlite(db_file)
    assert gen4_store.graph["S_Anupa"]["Rem_RukshaUshna"]["salience"] > 1.0
    assert gen4_store.graph["S_Anupa"]["Rem_Legacy"]["salience"] < 0.5

    svts = SVTSGenerator(g_macro, NetworkXMicroReader(gen4_store.query_pocket(societal_pocket)))
    recalled = svts.synthesize_task("T_GEN4", "S_Anupa", target_hops=1, max_window=1)
    assert recalled.target_node_ids == {"Rem_RukshaUshna"}

    # Anti-distortion: Dhrti guard blocks a contradictory role from corrupting societal Prama
    doc = CorpusDocument(corpus_id="charaka", lines=[["vaidyah", "rogam", "cikitsati"]])
    sutra_index = {"1.4.49": {"permitted_karakas": ["KARMA"], "is_apavada": False, "numeric_order": 49}}
    dhatu_catalog = {"01.1001": {"root_iast": "kit", "transitivity": "SAKARMAKA"}}

    class _CS:
        def get_document(self, cid):
            return doc if cid == "charaka" else None

        def get_variants(self, sp):
            return []

    class _SV:
        def matches_inflection(self, tokens, lemma, vibhakti, vacana, linga):
            return True

    val = KarakaValidator(_CS(), sutra_index, _SV(), dhatu_catalog)
    bad_edge = {
        "predicate_id": "Pred_Cikitsati",
        "target_node_id": "NP_Vaidya",
        "target_np": {"lemma": "vaidya", "vibhakti": "V1_PRATHAMA", "vacana": "EKAVACANA", "linga": "PUM", "purusa": "PRATHAMA_PURUSHA", "token_id": "t0"},
        "role": "KARMA",
        "sutra_ref": "1.4.49",
        "morph_confidence": 0.95,
        "citation_span": CitationSpan("charaka", doc.sha256, "1", 0, 0),
        "predicate_span": CitationSpan("charaka", doc.sha256, "1", 2, 2),
        "source_hash": doc.sha256,
    }
    rep = val.validate_clause_graph(
        "GEN4_DRIFT",
        {"dhatu_id": "01.1001", "prayoga": "KARTARI", "vacana": "EKAVACANA", "purusa": "PRATHAMA_PURUSHA"},
        [bad_edge],
        existing_prama={("Pred_Cikitsati", "NP_Vaidya"): "KARTA"},
    )
    assert rep["committed_edges"] == []
    assert any("DHRTI_CONTRADICTION_KARTA" in reason for _, reason in rep["rejected_edges"])
