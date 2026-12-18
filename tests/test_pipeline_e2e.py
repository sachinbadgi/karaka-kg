"""End-to-end Propose -> Verify (G1-G6, I1-I5) -> Commit -> SVTS tests."""

from dataclasses import dataclass
from typing import Dict, List

from karaka_kg.mapper.llm_mapper import LLMMapper
from karaka_kg.orchestrator.pipeline import KarakaPipelineOrchestrator
from karaka_kg.schema.models import CitationSpan, TypeRegistry
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.svts.generator import NetworkXMicroReader, SVTSGenerator
from karaka_kg.validator.citation_bridge import CorpusDocument
from karaka_kg.validator.karaka_rules import KarakaValidator


@dataclass
class _DummyVariant:
    lemma: str
    vibhakti: str
    alters: bool = False

    def supports_reading(self, lemma: str, vibhakti: str) -> bool:
        return self.lemma == lemma and self.vibhakti == vibhakti

    def alters_vibhakti(self, vibhakti: str) -> bool:
        return self.alters


class _MockCorpusStore:
    def __init__(self, docs: Dict[str, CorpusDocument]) -> None:
        self._docs = docs

    def get_document(self, corpus_id: str):
        return self._docs.get(corpus_id)

    def get_variants(self, span: CitationSpan):
        return []


class _MockSandhiVerifier:
    def matches_inflection(self, tokens: List[str], lemma: str, vibhakti: str, vacana: str, linga: str) -> bool:
        return bool(tokens) and bool(lemma)


def test_full_propose_verify_commit_svts_pipeline():
    doc = CorpusDocument(corpus_id="gita", lines=[["rāmaḥ", "grāmam", "gacchati"]])
    sutra_index = {
        "1.4.54": {"permitted_karakas": ["KARTA"], "is_apavada": False, "numeric_order": 54},
        "1.4.49": {"permitted_karakas": ["KARMA"], "is_apavada": False, "numeric_order": 49},
        "2.3.12": {"permitted_karakas": ["KARMA"], "is_apavada": True, "numeric_order": 200, "allows_intransitive_karma": True},
    }
    dhatu_catalog = {"01.0987": {"root_iast": "gam", "transitivity": "AKARMAKA"}}

    calls = {"n": 0}

    def fake_llm(_prompt: str):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"incomplete": True}  # triggers repair_clause()
        return {
            "predicate": {
                "surface_form": "gacchati",
                "lemma": "gam",
                "dhatu_id": "01.0987",
                "lakara": "LAT",
                "prayoga": "KARTARI",
                "purusa": "PRATHAMA_PURUSHA",
                "vacana": "EKAVACANA",
                "citation_span": {"corpus_id": "gita", "source_hash": doc.sha256, "line_range": "1", "token_start": 2, "token_end": 2},
            },
            "nominals": [
                {
                    "local_ref": "np_rama",
                    "surface_form": "rāmaḥ",
                    "lemma": "rāma",
                    "vibhakti": "V1_PRATHAMA",
                    "vacana": "EKAVACANA",
                    "linga": "PUM",
                    "purusa": "PRATHAMA_PURUSHA",
                    "citation_span": {"corpus_id": "gita", "source_hash": doc.sha256, "line_range": "1", "token_start": 0, "token_end": 0},
                },
                {
                    "local_ref": "np_grama",
                    "surface_form": "grāmam",
                    "lemma": "grāma",
                    "vibhakti": "V2_DVITIYA",
                    "vacana": "EKAVACANA",
                    "linga": "PUM",
                    "citation_span": {"corpus_id": "gita", "source_hash": doc.sha256, "line_range": "1", "token_start": 1, "token_end": 1},
                },
            ],
            "candidate_edges": [
                {"target_local_ref": "np_rama", "role": "KARTA", "sutra_ref": "1.4.54", "morph_confidence": 0.95},
                {"target_local_ref": "np_grama", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.90},
                {"target_local_ref": "np_grama", "role": "KARMA", "sutra_ref": "2.3.12", "morph_confidence": 0.92},
            ],
        }

    reg = NodeRegistry(sutra_catalog=sutra_index, dhatu_catalog=dhatu_catalog)
    val = KarakaValidator(_MockCorpusStore({"gita": doc}), sutra_index, _MockSandhiVerifier(), dhatu_catalog)
    store = InMemoryGraphStore()
    svts = SVTSGenerator(TypeRegistry(), NetworkXMicroReader(store.graph))
    orch = KarakaPipelineOrchestrator(LLMMapper(transport=fake_llm), reg, val, store, svts_generator=svts)

    res = orch.process_clause({"clause_id": "C1"}, candidate_sutras=[])
    # 2.3.12 (apavada) preempts 1.4.49 (utsarga) on np_grama -> 2 committed, 1 rejected
    assert res["committed_edge_count"] == 2
    assert res["rejected_edge_count"] == 1
    assert len(res["svts_tasks"]) == 1
    assert res["svts_tasks"][0].hop_count == 1
    assert len(store.audit_log) == 1
