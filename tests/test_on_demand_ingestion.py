"""Tests for VerifiedSourceFetcher and On-Demand Lazy Query Pipeline."""

from __future__ import annotations

import json
import pytest

from karaka_kg.mapper.fetcher import VerifiedSourceFetcher
from karaka_kg.mapper.llm_mapper import LLMMapper
from karaka_kg.orchestrator.pipeline import KarakaPipelineOrchestrator
from karaka_kg.schema.models import CitationSpan, ContextPocket
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.validator.citation_bridge import CorpusDocument
from karaka_kg.validator.karaka_rules import KarakaValidator


class _DynamicCorpusStore:
    def __init__(self) -> None:
        self._docs: dict[str, CorpusDocument] = {}

    def register_lines(self, corpus_id: str, lines: list[list[str]], sha256: str) -> None:
        self._docs[corpus_id] = CorpusDocument(corpus_id=corpus_id, lines=lines, sha256=sha256)

    def get_document(self, corpus_id: str):
        return self._docs.get(corpus_id)

    def get_variants(self, span: CitationSpan):
        return []


class _Sandhi:
    def matches_inflection(self, tokens, lemma, vibhakti, vacana, linga) -> bool:
        return bool(tokens) and bool(lemma)


def test_verified_source_fetcher_blocks_untrusted_domains():
    fetcher = VerifiedSourceFetcher(transport=lambda url: "vaidyah roginam cikitsati")
    pocket = ContextPocket(sthala="bhu_loka/anupa", kala="kali_yuga/varsha", patra="rogi_001")

    with pytest.raises(ValueError, match="Untrusted source domain rejected"):
        fetcher.fetch("https://untrusted-blog.example.com/post", "bad_doc", pocket)

    doc = fetcher.fetch("https://carakasamhitaonline.com/charaka/1", "charaka_1", pocket)
    assert doc["lines"] == [["vaidyah", "roginam", "cikitsati"]]
    assert len(doc["sha256"]) == 64


def test_on_demand_query_fetches_once_validates_and_caches_in_pocket():
    fetch_calls = {"n": 0}

    def _mock_http(_url: str) -> str:
        fetch_calls["n"] += 1
        return "vaidyah roginam cikitsati"

    fetcher = VerifiedSourceFetcher(transport=_mock_http)
    sutra_index = {
        "1.4.54": {"permitted_karakas": ["KARTA"], "is_apavada": False, "numeric_order": 54},
        "1.4.49": {"permitted_karakas": ["KARMA"], "is_apavada": False, "numeric_order": 49},
    }
    dhatu_catalog = {"01.1001": {"root_iast": "kit", "transitivity": "SAKARMAKA"}}

    def _mock_llm(prompt: str):
        payload = json.loads(prompt)
        sh = payload["clause"]["source_hash"]
        return {
            "predicate": {
                "surface_form": "cikitsati", "lemma": "kit", "dhatu_id": "01.1001",
                "lakara": "LAT", "prayoga": "KARTARI", "purusa": "PRATHAMA_PURUSHA", "vacana": "EKAVACANA",
                "citation_span": {"corpus_id": "charaka_1", "source_hash": sh, "line_range": "1", "token_start": 2, "token_end": 2},
            },
            "nominals": [
                {"local_ref": "np0", "surface_form": "vaidyah", "lemma": "vaidya", "vibhakti": "V1_PRATHAMA", "vacana": "EKAVACANA", "linga": "PUM", "purusa": "PRATHAMA_PURUSHA", "citation_span": {"corpus_id": "charaka_1", "source_hash": sh, "line_range": "1", "token_start": 0, "token_end": 0}},
                {"local_ref": "np1", "surface_form": "roginam", "lemma": "rogin", "vibhakti": "V2_DVITIYA", "vacana": "EKAVACANA", "linga": "PUM", "citation_span": {"corpus_id": "charaka_1", "source_hash": sh, "line_range": "1", "token_start": 1, "token_end": 1}},
            ],
            "candidate_edges": [
                {"target_local_ref": "np0", "role": "KARTA", "sutra_ref": "1.4.54", "morph_confidence": 0.95},
                {"target_local_ref": "np1", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.92},
            ],
        }

    reg = NodeRegistry(sutra_index, dhatu_catalog)
    val = KarakaValidator(_DynamicCorpusStore(), sutra_index, _Sandhi(), dhatu_catalog)
    store = InMemoryGraphStore()
    orch = KarakaPipelineOrchestrator(LLMMapper(transport=_mock_llm), reg, val, store)
    pocket = ContextPocket(sthala="bhu_loka/anupa", kala="kali_yuga/varsha", patra="rogi_001")

    # First query: pocket miss -> fetches from allowlisted domain, validates, stores
    res1 = orch.answer_on_demand("JIT_01", pocket, fetcher, "https://carakasamhitaonline.com/charaka/1", "charaka_1", [])
    assert res1["fetched_on_demand"] is True
    assert res1["edge_count"] == 2
    assert len(res1["svts_tasks"]) == 1
    assert fetch_calls["n"] == 1

    # Second query on same pocket: cache hit -> zero external fetches
    res2 = orch.answer_on_demand("JIT_01", pocket, fetcher, "https://carakasamhitaonline.com/charaka/1", "charaka_1", [])
    assert res2["fetched_on_demand"] is False
    assert res2["edge_count"] == 2
    assert fetch_calls["n"] == 1
