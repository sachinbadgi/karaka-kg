"""Stress test: Diplomatic multi-norm tension (India's statement on Russia-Ukraine conflict).

Demonstrates both what karaka-kg handles today (4-axis pocket isolation, Pāṇinian role
grounding, anti-hallucination, Steiner+PPR connectivity) and the exact mathematical gaps
when verified norms are in genuine strategic tension without inhibitory/trade-off weights.
"""

from __future__ import annotations

from karaka_kg.schema.models import ContextPocket, TypeRegistry
from karaka_kg.store.graph_engine import build_kg, compute_query_coverage_subgraph
from karaka_kg.store.graph_store import InMemoryGraphStore


def test_geopolitical_multi_norm_tension_connectivity_and_math_limits() -> None:
    store = InMemoryGraphStore()
    g_macro = TypeRegistry()

    pocket = ContextPocket(
        sthala="bhu_loka/new_delhi|europe/eastern_europe",
        kala="kali_yuga/contemporary/post_2022_conflict",
        patra="republic_of_india_diplomatic_history",
        parampara="strategic_autonomy_and_un_charter",
    )
    span = {"corpus_id": "mea_un_statements", "line_range": "1", "token_start": 0, "token_end": 0}

    tx = store.begin_tx()
    store.merge_subgraph(
        tx,
        build_kg(
            nodes=[
                {"id": "Pred_Diplomatic_Statement", "label": "PredicateNode", "lemma": "vadati", "citation_span": span},
                {"id": "Patra_India", "label": "NominalNode", "lemma": "RepublicOfIndia", "citation_span": span},
                {"id": "Sthala_Ukraine_Conflict", "label": "NominalNode", "lemma": "RussiaUkraineConflict", "citation_span": span},
                {"id": "Kala_Post2022", "label": "NominalNode", "lemma": "Post2022Epoch", "citation_span": span},
                {"id": "Parampara_UN_Charter", "label": "NominalNode", "lemma": "UNCharter_Sovereignty_TerritorialIntegrity", "citation_span": span},
                {"id": "Parampara_Strategic_Autonomy", "label": "NominalNode", "lemma": "StrategicAutonomy_DialogueAndDiplomacy", "citation_span": span},
                {"id": "Patra_Historical_Defense_Energy", "label": "NominalNode", "lemma": "HistoricalDefenseAndEnergyTies", "citation_span": span},
                {"id": "Patra_Quad_Western_Partners", "label": "NominalNode", "lemma": "QuadAndWesternPartnerships", "citation_span": span},
            ],
            edges=[
                {"source": "Pred_Diplomatic_Statement", "target": "Patra_India", "rel_type": "HAS_KARAKA", "role": "KARTA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Pred_Diplomatic_Statement", "target": "Sthala_Ukraine_Conflict", "rel_type": "HAS_KARAKA", "role": "ADHIKARANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Pred_Diplomatic_Statement", "target": "Kala_Post2022", "rel_type": "HAS_KARAKA", "role": "ADHIKARANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Pred_Diplomatic_Statement", "target": "Parampara_UN_Charter", "rel_type": "HAS_KARAKA", "role": "KARANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Pred_Diplomatic_Statement", "target": "Parampara_Strategic_Autonomy", "rel_type": "HAS_KARAKA", "role": "KARANA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Patra_India", "target": "Patra_Historical_Defense_Energy", "rel_type": "HAS_SAMBANDHA", "role": "SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span},
                {"source": "Patra_India", "target": "Patra_Quad_Western_Partners", "rel_type": "HAS_SAMBANDHA", "role": "SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span},
            ],
        ),
        g_macro,
        pocket=pocket,
        memory_tier="PRAMA",
    )
    store.commit_tx(tx)

    sub = store.query_pocket(pocket)
    assert sub.number_of_nodes() == 8
    assert sub.number_of_edges() == 7

    # Exact-match pocket lookup cannot generalize to a partial/broader pocket key
    broader_pocket = ContextPocket(
        sthala="bhu_loka/new_delhi",
        kala="kali_yuga/contemporary/post_2022_conflict",
        patra="republic_of_india_diplomatic_history",
        parampara="strategic_autonomy_and_un_charter",
    )
    assert store.query_pocket(broader_pocket).number_of_edges() == 0

    # Steiner Tree + Personalized PageRank unifies all competing norms into 1 connected subgraph,
    # proving connectivity (is_unified=True), but cannot score trade-offs or inhibitory vetoes.
    cov = compute_query_coverage_subgraph(
        sub,
        [
            "Pred_Diplomatic_Statement",
            "Sthala_Ukraine_Conflict",
            "Kala_Post2022",
            "Parampara_UN_Charter",
            "Parampara_Strategic_Autonomy",
            "Patra_Historical_Defense_Energy",
            "Patra_Quad_Western_Partners",
        ],
        top_k=10,
    )
    assert cov["is_unified"] is True
    assert cov["coverage_ratio"] == 1.0
    assert cov["steiner_edge_count"] == 7


def test_scriptural_math_upgrades_samanya_badha_yukti_and_witness_depth() -> None:
    store = InMemoryGraphStore()
    g_macro = TypeRegistry()
    span = {"corpus_id": "mea_un_statements", "line_range": "1", "token_start": 0, "token_end": 0}

    parent_pocket = ContextPocket(
        sthala="bhu_loka",
        kala="kali_yuga/contemporary",
        patra="republic_of_india",
        parampara="strategic_autonomy",
    )
    child_pocket = ContextPocket(
        sthala="bhu_loka/new_delhi",
        kala="kali_yuga/contemporary/post_2022_conflict",
        patra="republic_of_india",
        parampara="strategic_autonomy",
    )

    tx = store.begin_tx()
    store.merge_subgraph(
        tx,
        build_kg(
            nodes=[
                {"id": "Pred_Policy", "label": "PredicateNode", "lemma": "vadati", "citation_span": span},
                {"id": "Sovereignty_Norm", "label": "NominalNode", "lemma": "UNCharter", "citation_span": span},
            ],
            edges=[
                {"source": "Pred_Policy", "target": "Sovereignty_Norm", "rel_type": "HAS_KARAKA", "role": "KARANA", "salience": 1.5, "verification_status": "VERIFIED", "citation_span": span},
            ],
        ),
        g_macro,
        pocket=parent_pocket,
        memory_tier="PRAMA",
    )
    # Child pocket adds StrategicAutonomy (corroborated twice -> witness_count=2) + Bādha veto on Unilateral_Sanctions
    for _ in range(2):
        store.merge_subgraph(
            tx,
            build_kg(
                nodes=[
                    {"id": "Pred_Policy", "label": "PredicateNode", "lemma": "vadati", "citation_span": span},
                    {"id": "Dialogue_Diplomacy", "label": "NominalNode", "lemma": "DialogueAndDiplomacy", "citation_span": span},
                    {"id": "Unilateral_Sanctions", "label": "NominalNode", "lemma": "UnilateralSanctions", "citation_span": span},
                ],
                edges=[
                    {"source": "Pred_Policy", "target": "Dialogue_Diplomacy", "rel_type": "HAS_KARAKA", "role": "KARANA", "salience": 2.0, "verification_status": "VERIFIED", "citation_span": span},
                    {"source": "Pred_Policy", "target": "Unilateral_Sanctions", "rel_type": "HAS_KARAKA", "role": "KARANA", "polarity": "INHIBITORY", "salience": 2.5, "verification_status": "VERIFIED", "citation_span": span},
                ],
            ),
            g_macro,
            pocket=child_pocket,
            memory_tier="PRAMA",
        )
    store.commit_tx(tx)

    # 1. Sāmānya-Viśeṣa: exact lookup sees 2 child edges; inherit_samanya=True inherits Sovereignty_Norm too (3 edges)
    assert store.query_pocket(child_pocket, inherit_samanya=False).number_of_edges() == 2
    inherited = store.query_pocket(child_pocket, inherit_samanya=True)
    assert inherited.number_of_edges() == 3
    assert "Sovereignty_Norm" in inherited

    # 2. Bādha veto + Yukti scoring + Pramāṇa-bāhulya witness depth
    cov = compute_query_coverage_subgraph(
        inherited,
        ["Pred_Policy", "Sovereignty_Norm", "Dialogue_Diplomacy"],
        min_witness_depth=2,
    )
    assert cov["is_unified"] is True
    assert "Unilateral_Sanctions" in cov["inhibited_nodes"]
    assert cov["norm_scores"]["Dialogue_Diplomacy"] == 4.0  # 2.0 salience * 2 witnesses
    assert cov["norm_scores"]["Unilateral_Sanctions"] == -5.0  # inhibited by Bādha (-2.5 * 2)
    assert cov["meets_depth"] is False  # inherited Sovereignty_Norm has only 1 witness
    assert cov["shallow_edges"] == [("Pred_Policy", "Sovereignty_Norm", 1)]


def test_orchestrator_closed_loop_corroboration_deepening() -> None:
    from karaka_kg.mapper.fetcher import VerifiedSourceFetcher
    from karaka_kg.orchestrator.pipeline import KarakaPipelineOrchestrator
    from karaka_kg.schema.models import CitationSpan
    from karaka_kg.schema.registry import NodeRegistry
    from karaka_kg.validator.citation_bridge import CorpusDocument
    from karaka_kg.validator.karaka_rules import KarakaValidator

    class _MemCorpus:
        def __init__(self) -> None:
            self._docs: dict[str, CorpusDocument] = {}

        def register_lines(self, corpus_id: str, lines: list[list[str]], sha256: str) -> None:
            self._docs[corpus_id] = CorpusDocument(corpus_id=corpus_id, lines=lines, sha256=sha256)

        def get_document(self, corpus_id: str) -> CorpusDocument | None:
            return self._docs.get(corpus_id)

        def get_variants(self, span: CitationSpan) -> list[object]:
            return []

    class _MemSandhi:
        def matches_inflection(self, tokens: list[str], lemma: str, vibhakti: str, vacana: str, linga: str) -> bool:
            return len(tokens) > 0

    class _MemMapper:
        def map_clause(self, clause_payload: dict[str, object], candidate_sutras: list[dict[str, object]]) -> dict[str, object]:
            h = str(clause_payload["source_hash"])
            cid = "mea_corpus_v1"
            return {
                "predicate": {
                    "surface_form": "vadati",
                    "lemma": "vad",
                    "dhatu_id": "01.1164",
                    "lakara": "LAT",
                    "prayoga": "KARTARI",
                    "purusa": "PRATHAMA",
                    "vacana": "EKAVACANA",
                    "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 0, "token_end": 0},
                },
                "nominals": [
                    {"local_ref": "n_karta", "surface_form": "bharatam", "lemma": "RepublicOfIndia", "vibhakti": "V1_PRATHAMA", "vacana": "EKAVACANA", "linga": "NAPUMSAKA", "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 1, "token_end": 1}},
                    {"local_ref": "n_karana", "surface_form": "shantih", "lemma": "DialogueAndDiplomacy", "vibhakti": "V3_TRITIYA", "vacana": "EKAVACANA", "linga": "STRI", "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 2, "token_end": 2}},
                ],
                "candidate_edges": [
                    {"target_local_ref": "n_karta", "role": "KARTA", "sutra_ref": "1.4.54", "morph_confidence": 0.95},
                    {"target_local_ref": "n_karana", "role": "KARANA", "sutra_ref": "1.4.42", "morph_confidence": 0.92},
                ],
            }

    sutra_index = {
        "1.4.54": {"permitted_karakas": ["KARTA"], "is_apavada": False, "numeric_order": 54},
        "1.4.42": {"permitted_karakas": ["KARANA"], "is_apavada": False, "numeric_order": 42},
    }
    dhatu_catalog = {"01.1164": {"root_iast": "vad", "transitivity": "SAKARMAKA"}}
    store = InMemoryGraphStore()
    val = KarakaValidator(_MemCorpus(), sutra_index, _MemSandhi(), dhatu_catalog)
    orch = KarakaPipelineOrchestrator(_MemMapper(), NodeRegistry(sutra_index, dhatu_catalog), val, store)
    pocket = ContextPocket(sthala="bhu_loka/new_delhi", kala="kali_yuga/contemporary", patra="india", parampara="strategic_autonomy")

    fetcher = VerifiedSourceFetcher(transport=lambda u: "vadati bharatam shantih" if "mea_1" in u else "vadati bharatam shantih mea2")
    res = orch.answer_on_demand(
        clause_id="INDIA_STMT",
        pocket=pocket,
        fetcher=fetcher,
        source_url="https://sanskritlibrary.org/mea_1",
        corpus_id="mea_corpus_v1",
        candidate_sutras=[],
        min_witness_depth=2,
        corroboration_sources=[("https://ashtadhyayi.com/mea_2", "mea_corpus_v1")],
    )
    assert res["fetched_on_demand"] is True
    assert res["corroboration_fetches"] == 1
    assert res["meets_depth"] is True
    assert res["shallow_edges"] == []
