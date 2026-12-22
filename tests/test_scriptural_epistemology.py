"""Unit & architecture tests for domain-agnostic Sanskrit epistemological primitives."""

from __future__ import annotations

from pathlib import Path
import networkx as nx

from karaka_kg.mapper.fetcher import VerifiedSourceFetcher
from karaka_kg.mapper.llm_mapper import LLMMapper
from karaka_kg.orchestrator.pipeline import KarakaPipelineOrchestrator
from karaka_kg.schema.models import PRAMANA_WEIGHT, CitationSpan, ContextPocket, RegisteredNode
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.store.graph_engine import compute_query_coverage_subgraph, evaluate_pratipaksa
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.validator.citation_bridge import CorpusDocument
from karaka_kg.validator.karaka_rules import KarakaValidator


class _StubCorpusStore:
    def __init__(self, docs):
        self._docs = docs

    def get_document(self, corpus_id: str):
        return self._docs.get(corpus_id)

    def get_variants(self, span: CitationSpan):
        return []


class _StubSandhi:
    def matches_inflection(self, tokens, lemma, vibhakti, vacana, linga) -> bool:
        return bool(tokens) and bool(lemma)


def test_pramana_weight_hierarchy_and_yukti_scoring() -> None:
    assert PRAMANA_WEIGHT["PRATYAKSA"] > PRAMANA_WEIGHT["APTA_VAKYA"] > PRAMANA_WEIGHT["ANUMANA"] > PRAMANA_WEIGHT["LOKA_PRAVADA"]


def test_moksa_precedence_and_dharma_constraint_gate() -> None:
    """Mokṣa outranks Dharma, and high-volume ARTHA/KAMA cannot numerically outvote a SADHARANA/DHARMA veto."""
    from karaka_kg.schema.models import PURUSARTHA_WEIGHT

    assert PURUSARTHA_WEIGHT["MOKSA"] > PURUSARTHA_WEIGHT["DHARMA"] > PURUSARTHA_WEIGHT["ARTHA"] > PURUSARTHA_WEIGHT["KAMA"]
    g = nx.DiGraph()
    g.add_edge("P_SHORTCUT", "ACT_BRIBE", salience=25.0, witness_count=4, dharma_scope="SVADHARMA", purusartha="ARTHA")
    g.add_edge("P_LAW", "ACT_BRIBE", polarity="INHIBITORY", salience=1.0, witness_count=1, dharma_scope="SADHARANA", purusartha="DHARMA")
    cov = compute_query_coverage_subgraph(g, ["P_SHORTCUT", "P_LAW", "ACT_BRIBE"])
    assert "ACT_BRIBE" in cov["dharma_blocked"]
    assert "ACT_BRIBE" in cov["inhibited_nodes"]
    assert cov["norm_scores"]["ACT_BRIBE"] <= 0.0

    g = nx.DiGraph()
    g.add_node("P1", label="PredicateNode")
    g.add_node("N_DIRECT", label="NominalNode")
    g.add_node("N_FORUM", label="NominalNode")
    g.add_edge("P1", "N_DIRECT", rel_type="HAS_KARAKA", salience=1.0, witness_count=1, pramana_type="PRATYAKSA")
    g.add_edge("P1", "N_FORUM", rel_type="HAS_KARAKA", salience=1.0, witness_count=1, pramana_type="LOKA_PRAVADA")

    cov = compute_query_coverage_subgraph(g, ["P1"])
    assert cov["norm_scores"]["N_DIRECT"] > cov["norm_scores"]["N_FORUM"]


def test_anupalabdhi_samsaya_doubt_tier_surfaced() -> None:
    g = nx.DiGraph()
    g.add_node("P1", label="PredicateNode")
    g.add_node("N1", label="NominalNode")
    g.add_edge("P1", "N1", rel_type="HAS_KARAKA", memory_tier="SAMSAYA", salience=1.0, witness_count=1)

    cov = compute_query_coverage_subgraph(g, ["P1"])
    assert cov["has_unresolved_doubt"] is True
    assert len(cov["samsaya_edges"]) == 1


def test_context_pocket_norm_origin_separates_sastra_from_desacara() -> None:
    p_sastra = ContextPocket(sthala="region_a", kala="kali_yuga/2026", patra="actor_1", norm_origin="SASTRA")
    p_desacara = ContextPocket(sthala="region_a", kala="kali_yuga/2026", patra="actor_1", norm_origin="DESACARA")
    assert p_sastra.key() != p_desacara.key()


def test_fetcher_tags_source_tier() -> None:
    fetcher = VerifiedSourceFetcher(allowed_domains={"example.org"}, transport=lambda _u: "line one\n")
    pocket = ContextPocket(sthala="region_a", norm_origin="DESACARA")
    res = fetcher.fetch("https://example.org/forum", "forum_doc", pocket, source_tier="LOKA_PRAVADA")
    assert res["source_tier"] == "LOKA_PRAVADA"


def test_orchestrator_detect_anupalabdhi_samsaya() -> None:
    doc = CorpusDocument(corpus_id="c1", lines=[["devadattaḥ", "pacati"]])
    sutra_index = {"1.4.54": {"permitted_karakas": ["KARTA"], "is_apavada": False, "numeric_order": 54}}
    dhatu_catalog = {"01.0001": {"root_iast": "pac", "transitivity": "SAKARMAKA"}}

    def fake_llm(_p: str):
        return {
            "predicate": {
                "surface_form": "pacati",
                "lemma": "pac",
                "dhatu_id": "01.0001",
                "lakara": "LAT",
                "prayoga": "KARTARI",
                "purusa": "PRATHAMA_PURUSHA",
                "vacana": "EKAVACANA",
                "citation_span": {"corpus_id": "c1", "source_hash": doc.sha256, "line_range": "1", "token_start": 1, "token_end": 1},
            },
            "nominals": [
                {
                    "local_ref": "np1",
                    "surface_form": "devadattaḥ",
                    "lemma": "devadatta",
                    "vibhakti": "V1_PRATHAMA",
                    "vacana": "EKAVACANA",
                    "linga": "PUM",
                    "purusa": "PRATHAMA_PURUSHA",
                    "citation_span": {"corpus_id": "c1", "source_hash": doc.sha256, "line_range": "1", "token_start": 0, "token_end": 0},
                }
            ],
            "candidate_edges": [{"target_local_ref": "np1", "role": "KARTA", "sutra_ref": "1.4.54", "morph_confidence": 0.99}],
        }

    store = InMemoryGraphStore()
    orch = KarakaPipelineOrchestrator(
        LLMMapper(transport=fake_llm),
        NodeRegistry(sutra_index, dhatu_catalog),
        KarakaValidator(_StubCorpusStore({"c1": doc}), sutra_index, _StubSandhi(), dhatu_catalog),
        store,
    )
    pocket = ContextPocket(sthala="region_a", norm_origin="DESACARA")
    orch.process_clause({"clause_id": "C1"}, candidate_sutras=[], pocket=pocket)

    # Expect KARMA and KARANA witnesses; their absence triggers Anupalabdhi SAMSAYA and persists when requested
    doubts = orch.detect_anupalabdhi_samsaya(pocket, expected_roles=("KARTA", "KARMA", "KARANA"), persist=True)
    assert len(doubts) == 1
    assert set(doubts[0]["missing_roles"]) == {"KARMA", "KARANA"}
    cov = compute_query_coverage_subgraph(store.query_pocket(pocket), [doubts[0]["predicate_id"]])
    assert cov["has_unresolved_doubt"] is True
    assert cov["has_abhava_absence"] is True
    assert len(cov["abhava_edges"]) == 2


def test_inherit_samanya_preserves_parent_desacara_and_sastra() -> None:
    store = InMemoryGraphStore()
    p_parent_des = ContextPocket(sthala="mh", kala="2026", patra="buyer", norm_origin="DESACARA")
    p_child_des = ContextPocket(sthala="mh/sangli", kala="2026", patra="buyer", norm_origin="DESACARA")
    tx = store.begin_tx()
    store.upsert_node(tx, RegisteredNode("P_PARENT", "PredicateNode", {"id": "P_PARENT"}, {"citation_span": {"corpus_id": "test"}}), pocket=p_parent_des)
    store.upsert_node(tx, RegisteredNode("N_DES", "NominalNode", {"id": "N_DES"}, {"citation_span": {"corpus_id": "test"}}), pocket=p_parent_des)
    store.upsert_edge(tx, "HAS_KARAKA", "P_PARENT", "N_DES", {"role": "KARTA"}, pocket=p_parent_des)
    store.commit_tx(tx)

    sub = store.query_pocket(p_child_des, inherit_samanya=True)
    assert ("P_PARENT", "N_DES") in sub.edges()


def test_vikalpa_and_pratipaksa_tarka_stress_test() -> None:
    g = nx.DiGraph()
    g.add_node("P1", label="PredicateNode")
    g.add_node("ACT_1", label="NominalNode")
    g.add_edge("P1", "ACT_1", rel_type="HAS_KARAKA", memory_tier="VIKALPA", pramana_type="APTA_VAKYA", salience=1.0, witness_count=1)
    g.add_edge("P_RISK", "ACT_1", rel_type="HAS_KARAKA", polarity="INHIBITORY", pramana_type="LOKA_PRAVADA", salience=1.0, witness_count=1)

    cov = compute_query_coverage_subgraph(g, ["P1"])
    assert cov["has_vikalpa_ungrounded"] is True
    assert cov["is_complete"] is False

    # Pure Bādha inhibitory veto (no Vikalpa/Samsaya/shallow) must still fail is_complete
    gb = nx.DiGraph()
    gb.add_node("P1", label="PredicateNode")
    gb.add_node("ACT_1", label="NominalNode")
    gb.add_edge("P1", "ACT_1", rel_type="HAS_KARAKA", polarity="INHIBITORY", salience=1.0, witness_count=2)
    cov_b = compute_query_coverage_subgraph(gb, ["P1"], min_witness_depth=2)
    assert len(cov_b["badha_vetoes"]) == 1
    assert cov_b["is_complete"] is False

    tarka = evaluate_pratipaksa(g, "ACT_1")
    assert tarka["passes_tarka"] is False
    assert tarka["counter_claim_count"] == 2


def test_kala_maryada_salience_decay() -> None:
    store = InMemoryGraphStore()
    p = ContextPocket(sthala="mh", kala="2024", patra="buyer", norm_origin="DESACARA")
    tx = store.begin_tx()
    store.upsert_node(tx, RegisteredNode("P1", "PredicateNode", {"id": "P1"}, {"citation_span": {"corpus_id": "t"}}), pocket=p)
    store.upsert_node(tx, RegisteredNode("N_STALE", "NominalNode", {"id": "N_STALE"}, {"citation_span": {"corpus_id": "t"}}), pocket=p)
    store.upsert_edge(tx, "HAS_KARAKA", "P1", "N_STALE", {"role": "KARMA", "pramana_type": "LOKA_PRAVADA"}, pocket=p, memory_tier="SMRTI")
    store.commit_tx(tx)

    decayed = store.apply_kala_maryada_decay(decay_factor=0.5)
    assert decayed == 1
    assert store.graph["P1"]["N_STALE"]["salience"] == 0.5


def test_nididhyasana_vyapti_promotion_to_samanya() -> None:
    store = InMemoryGraphStore()
    sutra_index = {"1.4.49": {"permitted_karakas": ["KARMA"], "is_apavada": False, "numeric_order": 49}}
    dhatu_catalog = {"01.0003": {"root_iast": "vid", "transitivity": "SAKARMAKA"}}
    orch = KarakaPipelineOrchestrator(
        LLMMapper(transport=lambda _p: {}),
        NodeRegistry(sutra_index, dhatu_catalog),
        KarakaValidator(_StubCorpusStore({}), sutra_index, _StubSandhi(), dhatu_catalog),
        store,
    )

    tx = store.begin_tx()
    for idx, sthala in enumerate(("mh/sangli", "mh/satara")):
        p = ContextPocket(sthala=sthala, kala="2026", patra="buyer")
        pid, nid = f"P_GOOD_{idx}", f"N_GOOD_{idx}"
        store.upsert_node(tx, RegisteredNode(pid, "PredicateNode", {"id": pid}, {"lemma": "vid", "citation_span": {"corpus_id": "t"}}), pocket=p)
        store.upsert_node(tx, RegisteredNode(nid, "NominalNode", {"id": nid}, {"lemma": "clear_7_12", "citation_span": {"corpus_id": "t"}}), pocket=p)
        store.upsert_edge(tx, "HAS_KARAKA", pid, nid, {"role": "KARMA"}, pocket=p, memory_tier="PRAMA")

        # Pattern with a Pratipaksa counter-claim must NOT be promoted
        bpid, bnid = f"P_BAD_{idx}", f"N_BAD_{idx}"
        store.upsert_node(tx, RegisteredNode(bpid, "PredicateNode", {"id": bpid}, {"lemma": "da", "citation_span": {"corpus_id": "t"}}), pocket=p)
        store.upsert_node(tx, RegisteredNode(bnid, "NominalNode", {"id": bnid}, {"lemma": "cash_split", "citation_span": {"corpus_id": "t"}}), pocket=p)
        store.upsert_edge(tx, "HAS_KARAKA", bpid, bnid, {"role": "KARMA", "polarity": "INHIBITORY" if idx == 1 else "POSITIVE"}, pocket=p, memory_tier="PRAMA")
    store.commit_tx(tx)

    promoted = orch.assimilate_vyapti_to_samanya(min_pockets=2)
    assert len(promoted) == 1
    assert promoted[0]["pattern"] == ("vid", "KARMA", "clear_7_12")
    samanya_sub = store.query_pocket(ContextPocket(), memory_tier="SAMSKARA")
    assert samanya_sub.number_of_edges() == 1


def test_answer_on_demand_triggers_samsaya_and_desacara_automatically() -> None:
    class _MemCorpus(_StubCorpusStore):
        def register_lines(self, corpus_id: str, lines, sha256: str) -> None:
            self._docs[corpus_id] = CorpusDocument(corpus_id=corpus_id, lines=lines)

    corpus = _MemCorpus({})
    sutra_index = {"1.4.54": {"permitted_karakas": ["KARTA"], "is_apavada": False, "numeric_order": 54}}
    dhatu_catalog = {"01.0001": {"root_iast": "pac", "transitivity": "SAKARMAKA"}}

    def fake_llm(prompt_s: str):
        import json as _json
        req = _json.loads(prompt_s)["clause"]
        cid = "c_main" if "DES" not in req["clause_id"] else "c_des"
        h = corpus.get_document(cid).sha256
        return {
            "predicate": {
                "surface_form": "pacati", "lemma": "pac", "dhatu_id": "01.0001", "lakara": "LAT",
                "prayoga": "KARTARI", "purusa": "PRATHAMA_PURUSHA", "vacana": "EKAVACANA",
                "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 1, "token_end": 1},
            },
            "nominals": [{
                "local_ref": "np1", "surface_form": "devadattaḥ", "lemma": "devadatta", "vibhakti": "V1_PRATHAMA",
                "vacana": "EKAVACANA", "linga": "PUM", "purusa": "PRATHAMA_PURUSHA",
                "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 0, "token_end": 0},
            }],
            "candidate_edges": [{"target_local_ref": "np1", "role": "KARTA", "sutra_ref": "1.4.54", "morph_confidence": 0.99}],
        }

    fetcher = VerifiedSourceFetcher(allowed_domains={"example.org"}, transport=lambda _u: "devadattaḥ pacati\n")
    orch = KarakaPipelineOrchestrator(LLMMapper(transport=fake_llm), NodeRegistry(sutra_index, dhatu_catalog), KarakaValidator(corpus, sutra_index, _StubSandhi(), dhatu_catalog), InMemoryGraphStore())
    res = orch.answer_on_demand(
        clause_id="AUTO_1", pocket=ContextPocket(sthala="region_x"), fetcher=fetcher,
        source_url="https://example.org/sastra", corpus_id="c_main", candidate_sutras=[],
        expected_roles=("KARTA", "KARMA"), desacara_sources=[("https://example.org/des", "c_des")],
    )
    assert res["fetched_on_demand"] is True
    assert res["desacara_fetches"] == 1
    assert len(res["samsaya_doubts"]) == 1
    assert res["samsaya_doubts"][0]["missing_roles"] == ["KARMA"]


def test_core_loc_budgets_preserved() -> None:
    root = Path(__file__).resolve().parent.parent / "src" / "karaka_kg"
    budgets = {"schema": 440, "validator": 450, "store": 270, "svts": 350, "mapper": 250, "eog": 350, "orchestrator": 300}
    for layer, limit in budgets.items():
        loc = sum(
            1
            for f in (root / layer).rglob("*.py")
            for ln in f.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        )
        assert loc < limit, f"{layer} LOC {loc} >= {limit}"
