"""Standalone Ayurveda (Sthala-Kāla-Pātra) + Anti-Hallucination sample using local Qwen."""

from __future__ import annotations

import json
import urllib.request
from typing import Any, Dict, List

from karaka_kg.mapper.llm_mapper import DEFAULT_MODEL, DEFAULT_OLLAMA_URL, LLMMapper
from karaka_kg.orchestrator.pipeline import KarakaPipelineOrchestrator
from karaka_kg.schema.models import CitationSpan, TypeRegistry
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.svts.generator import NetworkXMicroReader, SVTSGenerator
from karaka_kg.svts.spec_emitter import emit_svts_specs
from karaka_kg.validator.citation_bridge import CorpusDocument
from karaka_kg.validator.karaka_rules import KarakaValidator


class _SampleCorpusStore:
    def __init__(self, docs: Dict[str, CorpusDocument]) -> None:
        self._docs = docs

    def get_document(self, corpus_id: str) -> CorpusDocument | None:
        return self._docs.get(corpus_id)

    def get_variants(self, span: CitationSpan) -> List[Any]:
        return []


class _SampleSandhiVerifier:
    def matches_inflection(self, tokens: List[str], lemma: str, vibhakti: str, vacana: str, linga: str) -> bool:
        return bool(tokens) and bool(lemma)


def _make_qwen_transport(corpus_id: str, source_hash: str) -> Any:
    def _call(prompt: str) -> Dict[str, Any]:
        sys_inst = (
            "You are a Paninian Sanskrit karaka analyzer. Return ONLY a JSON object with keys:\n"
            '  "predicate": {surface_form, lemma, dhatu_id, lakara, prayoga, purusa, vacana, citation_span}\n'
            '  "nominals": list of {local_ref, surface_form, lemma, vibhakti, vacana, linga, purusa, citation_span}\n'
            '  "candidate_edges": list of {target_local_ref, role, sutra_ref, morph_confidence}\n'
            f'Each citation_span must have: {{corpus_id: "{corpus_id}", source_hash: "{source_hash}", '
            'line_range: "1", token_start: <int>, token_end: <int>}.\n'
        )
        payload = json.dumps({"model": DEFAULT_MODEL, "prompt": sys_inst + prompt, "stream": False, "format": "json"}).encode()
        req = urllib.request.Request(DEFAULT_OLLAMA_URL, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(json.loads(resp.read().decode())["response"])

    return _call


def run_sample() -> None:
    doc = CorpusDocument(
        corpus_id="charaka_skp",
        lines=[["vaidyaḥ", "varṣāsu", "ānūpe", "rogiṇam", "oṣadhena", "cikitsati"]],
    )
    sutra_index = {
        "1.4.54": {"permitted_karakas": ["KARTA"], "is_apavada": False, "numeric_order": 54},
        "1.4.45": {"permitted_karakas": ["ADHIKARANA"], "is_apavada": False, "numeric_order": 45},
        "1.4.49": {"permitted_karakas": ["KARMA"], "is_apavada": False, "numeric_order": 49},
        "1.4.42": {"permitted_karakas": ["KARANA"], "is_apavada": False, "numeric_order": 42},
    }
    dhatu_catalog = {
        "01.1001": {"root_iast": "kit", "transitivity": "SAKARMAKA"},
        "02.0059": {"root_iast": "svap", "transitivity": "AKARMAKA"},
    }
    reg = NodeRegistry(sutra_index, dhatu_catalog)
    val = KarakaValidator(_SampleCorpusStore({"charaka_skp": doc}), sutra_index, _SampleSandhiVerifier(), dhatu_catalog)
    store = InMemoryGraphStore()
    svts = SVTSGenerator(TypeRegistry(), NetworkXMicroReader(store.graph))
    orch = KarakaPipelineOrchestrator(LLMMapper(transport=_make_qwen_transport("charaka_skp", doc.sha256)), reg, val, store, svts)

    clause = {
        "clause_id": "AYU_SKP_01",
        "tokens": [
            {"idx": 0, "surface": "vaidyaḥ", "lemma": "vaidya", "vibhakti": "V1_PRATHAMA", "vacana": "EKAVACANA", "linga": "PUM", "purusa": "PRATHAMA_PURUSHA"},
            {"idx": 1, "surface": "varṣāsu", "lemma": "varṣā", "vibhakti": "V7_SAPTAMI", "vacana": "BAHUVACANA", "linga": "STRI", "dimension": "KALA"},
            {"idx": 2, "surface": "ānūpe", "lemma": "ānūpa", "vibhakti": "V7_SAPTAMI", "vacana": "EKAVACANA", "linga": "PUM", "dimension": "STHALA"},
            {"idx": 3, "surface": "rogiṇam", "lemma": "rogin", "vibhakti": "V2_DVITIYA", "vacana": "EKAVACANA", "linga": "PUM", "dimension": "PATRA"},
            {"idx": 4, "surface": "oṣadhena", "lemma": "oṣadha", "vibhakti": "V3_TRITIYA", "vacana": "EKAVACANA", "linga": "NAPUMSAKA"},
            {"idx": 5, "surface": "cikitsati", "lemma": "kit", "dhatu_id": "01.1001", "lakara": "LAT", "prayoga": "KARTARI", "purusa": "PRATHAMA_PURUSHA", "vacana": "EKAVACANA"},
        ],
    }
    res = orch.process_clause(clause, candidate_sutras=[{"sutra_id": k, **v} for k, v in sutra_index.items()])
    specs = emit_svts_specs(store.graph, domain="AyurvedaSKP")

    # Anti-hallucination probe: LLM hallucinates KARMA on an AKARMAKA root + fake sutra_ref + bad source_hash
    hallucinated_proposal = {
        "predicate": {
            "surface_form": "svapiti", "lemma": "svap", "dhatu_id": "02.0059",
            "lakara": "LAT", "prayoga": "KARTARI", "purusa": "PRATHAMA_PURUSHA", "vacana": "EKAVACANA",
            "citation_span": {"corpus_id": "charaka_skp", "source_hash": doc.sha256, "line_range": "1", "token_start": 0, "token_end": 0},
        },
        "nominals": [
            {
                "local_ref": "np_bad_karma", "surface_form": "rogiṇam", "lemma": "rogin",
                "vibhakti": "V2_DVITIYA", "vacana": "EKAVACANA", "linga": "PUM",
                "citation_span": {"corpus_id": "charaka_skp", "source_hash": doc.sha256, "line_range": "1", "token_start": 3, "token_end": 3},
            },
            {
                "local_ref": "np_fake_sutra", "surface_form": "varṣāsu", "lemma": "varṣā",
                "vibhakti": "V7_SAPTAMI", "vacana": "BAHUVACANA", "linga": "STRI",
                "citation_span": {"corpus_id": "charaka_skp", "source_hash": doc.sha256, "line_range": "1", "token_start": 1, "token_end": 1},
            },
        ],
        "candidate_edges": [
            {"target_local_ref": "np_bad_karma", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.99},
            {"target_local_ref": "np_fake_sutra", "role": "ADHIKARANA", "sutra_ref": "9.9.99", "morph_confidence": 0.99},
        ],
    }
    halluc_orch = KarakaPipelineOrchestrator(LLMMapper(transport=lambda _: hallucinated_proposal), reg, val, InMemoryGraphStore())
    halluc_res = halluc_orch.process_clause({"clause_id": "HALLUC_01"}, candidate_sutras=[])

    print(json.dumps({
        "qwen_live_run": {
            "tx_id": res["tx_id"],
            "committed_edges": res["committed_edge_count"],
            "rejected_edges": res["rejected_edge_count"],
            "svts_tasks": len(res["svts_tasks"]),
            "emitted_svts_requirements": len(specs["what"]["nodes"]),
        },
        "anti_hallucination_probe": {
            "committed_edges": halluc_res["committed_edge_count"],
            "rejected_edges": halluc_res["rejected_edge_count"],
            "audit_reasons": [reason for entry in halluc_orch.graph_store.audit_log for _, reason in entry["rejected"]],
        },
    }, indent=2))


if __name__ == "__main__":
    run_sample()
