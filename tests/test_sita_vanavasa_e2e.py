"""Validates Sthala/Kala reuse + Sita Patra/Parampara enrichment for 'Why did Rama take Sita to Vanavasa?'."""

from __future__ import annotations

import json
from typing import Dict, List

from karaka_kg.mapper.fetcher import VerifiedSourceFetcher
from karaka_kg.mapper.llm_mapper import LLMMapper
from karaka_kg.orchestrator.pipeline import KarakaPipelineOrchestrator
from karaka_kg.schema.models import CitationSpan, ContextPocket, TypeRegistry
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.store.graph_engine import build_kg, compute_query_coverage_subgraph
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.validator.citation_bridge import CorpusDocument
from karaka_kg.validator.karaka_rules import KarakaValidator


class _CorpusStore:
    def __init__(self) -> None:
        self._docs: Dict[str, CorpusDocument] = {}

    def register_lines(self, corpus_id: str, lines: List[List[str]], sha256: str) -> None:
        self._docs[corpus_id] = CorpusDocument(corpus_id=corpus_id, lines=lines, sha256=sha256)

    def get_document(self, corpus_id: str):
        return self._docs.get(corpus_id)

    def get_variants(self, span: CitationSpan):
        return []


class _Sandhi:
    def matches_inflection(self, tokens, lemma, vibhakti, vacana, linga) -> bool:
        return bool(tokens) and bool(lemma)


def test_why_rama_took_sita_reuses_sk_and_bridges_sahadharmini_parampara():
    g_macro = TypeRegistry()
    sutra_index = {
        "1.4.54": {"permitted_karakas": ["KARTA"], "is_apavada": False, "numeric_order": 54},
        "1.4.49": {"permitted_karakas": ["KARMA"], "is_apavada": False, "numeric_order": 49},
        "1.4.45": {"permitted_karakas": ["ADHIKARANA"], "is_apavada": False, "numeric_order": 45},
    }
    dhatu_catalog = {"01.0901": {"root_iast": "ni", "transitivity": "SAKARMAKA"}}
    store = InMemoryGraphStore()
    span = {"corpus_id": "valmiki_sarga27", "line_range": "1", "token_start": 0, "token_end": 0}

    # Pre-existing Sthala + Kala from Q1 (reused without re-fetching)
    p_sk = ContextPocket(sthala="bhu_loka/ayodhya", kala="treta_yuga/14_years", patra="context")
    tx = store.begin_tx()
    store.merge_subgraph(
        tx,
        build_kg(
            nodes=[
                {"id": "Sthala_Dandaka", "label": "NominalNode", "lemma": "Dandaka", "citation_span": span},
                {"id": "Kala_14Yrs", "label": "NominalNode", "lemma": "14Years", "citation_span": span},
            ],
            edges=[{"source": "Kala_14Yrs", "target": "Sthala_Dandaka", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span}],
        ),
        g_macro,
        pocket=p_sk,
        memory_tier="PRAMA",
    )
    store.commit_tx(tx)

    # Sufficiency gate detects Sita & SahadharminiDharma are missing (coverage_ratio < 1.0)
    cov_before = compute_query_coverage_subgraph(store.graph, ["Sthala_Dandaka", "Kala_14Yrs", "SahadharminiDharma"])
    assert cov_before["is_unified"] is False
    assert cov_before["coverage_ratio"] < 1.0

    # On-demand fetch for Sita + Sahadharmini Parampara
    fetcher = VerifiedSourceFetcher(
        allowed_domains={"valmikiramayan.net"},
        transport=lambda _u: "ramah sitam danda-vanam sahadharmini-dharmena ninaya",
    )

    def _llm(prompt: str):
        sh = json.loads(prompt)["clause"]["source_hash"]
        cid = "valmiki_sarga27"
        return {
            "predicate": {"surface_form": "ninaya", "lemma": "ni(took)", "dhatu_id": "01.0901", "lakara": "LIT", "prayoga": "KARTARI", "purusa": "PRATHAMA_PURUSHA", "vacana": "EKAVACANA", "citation_span": {"corpus_id": cid, "source_hash": sh, "line_range": "1", "token_start": 4, "token_end": 4}},
            "nominals": [
                {"local_ref": "n_rama", "surface_form": "ramah", "lemma": "Rama", "vibhakti": "V1_PRATHAMA", "vacana": "EKAVACANA", "linga": "PUM", "purusa": "PRATHAMA_PURUSHA", "citation_span": {"corpus_id": cid, "source_hash": sh, "line_range": "1", "token_start": 0, "token_end": 0}},
                {"local_ref": "n_sita", "surface_form": "sitam", "lemma": "Sita", "vibhakti": "V2_DVITIYA", "vacana": "EKAVACANA", "linga": "STRI", "citation_span": {"corpus_id": cid, "source_hash": sh, "line_range": "1", "token_start": 1, "token_end": 1}},
            ],
            "candidate_edges": [
                {"target_local_ref": "n_rama", "role": "KARTA", "sutra_ref": "1.4.54", "morph_confidence": 0.96},
                {"target_local_ref": "n_sita", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.95},
            ],
        }

    reg = NodeRegistry(sutra_index, dhatu_catalog)
    val = KarakaValidator(_CorpusStore(), sutra_index, _Sandhi(), dhatu_catalog)
    orch = KarakaPipelineOrchestrator(LLMMapper(transport=_llm), reg, val, store)
    p_sita = ContextPocket(sthala="bhu_loka/ayodhya", kala="treta_yuga/14_years", patra="sita", parampara="sahadharmini_dharma")
    res = orch.answer_on_demand("SITA_Q1", p_sita, fetcher, "https://valmikiramayan.net/ayodhya/sarga27", "valmiki_sarga27", [])
    assert res["fetched_on_demand"] is True
    assert res["edge_count"] == 2

    # Bridge Parampara (SahadharminiDharma) + reused Sthala/Kala into unified Steiner subgraph
    pred_id = next(n for n, d in store.graph.nodes(data=True) if d.get("label") == "PredicateNode")
    tx2 = store.begin_tx()
    store.merge_subgraph(
        tx2,
        build_kg([{"id": "SahadharminiDharma", "label": "NominalNode", "citation_span": span}], []),
        g_macro,
        pocket=p_sita,
    )
    store.upsert_edge(tx2, "HAS_KARAKA", pred_id, "Sthala_Dandaka", {"role": "ADHIKARANA", "sutra_ref": "1.4.45", "verification_status": "VERIFIED", "citation_span": span}, pocket=p_sita)
    store.upsert_edge(tx2, "HAS_KARAKA", pred_id, "SahadharminiDharma", {"role": "ADHIKARANA", "sutra_ref": "1.4.45", "verification_status": "VERIFIED", "citation_span": span}, pocket=p_sita)
    store.commit_tx(tx2)

    cov_after = compute_query_coverage_subgraph(store.graph, [pred_id, "Sthala_Dandaka", "Kala_14Yrs", "SahadharminiDharma"])
    assert cov_after["is_unified"] is True
    assert cov_after["coverage_ratio"] == 1.0
    assert set(["Sthala_Dandaka", "Kala_14Yrs", "SahadharminiDharma"]).issubset(set(cov_after["steiner_nodes"]))
