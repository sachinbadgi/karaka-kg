"""End-to-end demonstration of Nyāya Saṁśaya -> Parīkṣā -> Nirṇaya triggers and Nididhyāsana promotion."""

from __future__ import annotations

import json
from typing import Any, Dict

from karaka_kg.mapper.fetcher import VerifiedSourceFetcher
from karaka_kg.mapper.llm_mapper import LLMMapper
from karaka_kg.orchestrator.pipeline import KarakaPipelineOrchestrator
from karaka_kg.schema.models import CitationSpan, ContextPocket, RegisteredNode
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.store.graph_engine import compute_query_coverage_subgraph, evaluate_pratipaksa
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.validator.citation_bridge import CorpusDocument
from karaka_kg.validator.karaka_rules import KarakaValidator


class _DemoCorpus:
    def __init__(self) -> None:
        self._docs: Dict[str, CorpusDocument] = {}

    def register_lines(self, corpus_id: str, lines, sha256: str = "") -> CorpusDocument:
        doc = CorpusDocument(corpus_id=corpus_id, lines=lines)
        self._docs[corpus_id] = doc
        return doc

    def get_document(self, corpus_id: str):
        return self._docs.get(corpus_id)

    def get_variants(self, span: CitationSpan):
        return []


class _DemoSandhi:
    def matches_inflection(self, tokens, lemma, vibhakti, vacana, linga) -> bool:
        return bool(tokens) and bool(lemma)


def run_demo() -> Dict[str, Any]:
    corpus = _DemoCorpus()
    sutra_index = {
        "1.4.54": {"permitted_karakas": ["KARTA"], "is_apavada": False, "numeric_order": 54},
        "1.4.49": {"permitted_karakas": ["KARMA"], "is_apavada": False, "numeric_order": 49},
        "1.4.42": {"permitted_karakas": ["KARANA"], "is_apavada": False, "numeric_order": 42},
    }
    dhatu_catalog = {"01.0003": {"root_iast": "vid", "transitivity": "SAKARMAKA"}}

    def fake_llm(prompt_s: str) -> Dict[str, Any]:
        req = json.loads(prompt_s)["clause"]
        cid = "doc_desacara" if "DES" in req["clause_id"] else "doc_sastra"
        h = corpus.get_document(cid).sha256
        if cid == "doc_desacara":
            return {
                "predicate": {
                    "surface_form": "checks_bandh", "lemma": "vid", "dhatu_id": "01.0003", "lakara": "LAT",
                    "prayoga": "KARTARI", "purusa": "PRATHAMA_PURUSHA", "vacana": "EKAVACANA",
                    "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 0, "token_end": 0},
                },
                "nominals": [{
                    "local_ref": "np_des", "surface_form": "mojani_panan_rasta", "lemma": "mojani_panan_rasta",
                    "vibhakti": "V2_DVITIYA", "vacana": "EKAVACANA", "linga": "NAPUMSAKA",
                    "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 1, "token_end": 1},
                }],
                "candidate_edges": [{"target_local_ref": "np_des", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.95}],
            }
        return {
            "predicate": {
                "surface_form": "verifies_title", "lemma": "vid", "dhatu_id": "01.0003", "lakara": "LAT",
                "prayoga": "KARTARI", "purusa": "PRATHAMA_PURUSHA", "vacana": "EKAVACANA",
                "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 0, "token_end": 0},
            },
            "nominals": [{
                "local_ref": "np_712", "surface_form": "clear_7_12", "lemma": "clear_7_12",
                "vibhakti": "V2_DVITIYA", "vacana": "EKAVACANA", "linga": "NAPUMSAKA",
                "citation_span": {"corpus_id": cid, "source_hash": h, "line_range": "1", "token_start": 1, "token_end": 1},
            }],
            "candidate_edges": [{"target_local_ref": "np_712", "role": "KARMA", "sutra_ref": "1.4.49", "morph_confidence": 0.98}],
        }

    store = InMemoryGraphStore()
    orch = KarakaPipelineOrchestrator(
        LLMMapper(transport=fake_llm),
        NodeRegistry(sutra_index, dhatu_catalog),
        KarakaValidator(corpus, sutra_index, _DemoSandhi(), dhatu_catalog),
        store,
    )
    fetcher = VerifiedSourceFetcher(
        allowed_domains={"example.org"},
        transport=lambda u: "checks_bandh mojani_panan_rasta\n" if "des" in u else "verifies_title clear_7_12\n",
    )

    initial_nodes, initial_edges = store.graph.number_of_nodes(), store.graph.number_of_edges()

    # Step 1: Trigger on-demand ingestion + automatic Deśācāra fetch + Anupalabdhi Saṁśaya persistence
    walwa = ContextPocket(sthala="maharashtra/sangli/walwa", kala="kali_yuga/2026_08", patra="buyer")
    res = orch.answer_on_demand(
        clause_id="WALWA_PARCEL",
        pocket=walwa,
        fetcher=fetcher,
        source_url="https://example.org/sastra",
        corpus_id="doc_sastra",
        candidate_sutras=[],
        expected_roles=("KARTA", "KARMA", "KARANA"),
        desacara_sources=[("https://example.org/des", "doc_desacara")],
    )
    after_trigger_nodes, after_trigger_edges = store.graph.number_of_nodes(), store.graph.number_of_edges()
    walwa_cov = compute_query_coverage_subgraph(
        store.query_pocket(walwa),
        [n for n, d in store.query_pocket(walwa).nodes(data=True) if d.get("label") == "PredicateNode"],
    )

    # Step 2: Add a second corroborated PRAMA pocket (satara) & run Nididhyāsana Vyāpti promotion
    satara = ContextPocket(sthala="maharashtra/satara/karad", kala="kali_yuga/2026_08", patra="buyer")
    tx = store.begin_tx()
    store.upsert_node(tx, RegisteredNode("P_SAT", "PredicateNode", {"id": "P_SAT"}, {"lemma": "vid", "citation_span": {"corpus_id": "t"}}), pocket=satara)
    store.upsert_node(tx, RegisteredNode("N_SAT", "NominalNode", {"id": "N_SAT"}, {"lemma": "clear_7_12", "citation_span": {"corpus_id": "t"}}), pocket=satara)
    store.upsert_edge(tx, "HAS_KARAKA", "P_SAT", "N_SAT", {"role": "KARMA"}, pocket=satara, memory_tier="PRAMA")
    store.commit_tx(tx)

    promoted = orch.assimilate_vyapti_to_samanya(min_pockets=2)
    final_nodes, final_edges = store.graph.number_of_nodes(), store.graph.number_of_edges()

    return {
        "stage_0_initial": {"nodes": initial_nodes, "edges": initial_edges},
        "stage_1_after_triggers": {
            "nodes": after_trigger_nodes,
            "edges": after_trigger_edges,
            "desacara_fetches": res["desacara_fetches"],
            "samsaya_doubts_persisted": res["samsaya_doubts"],
            "walwa_is_complete": walwa_cov["is_complete"],
            "walwa_has_unresolved_doubt": walwa_cov["has_unresolved_doubt"],
            "walwa_abhava_edges": walwa_cov["abhava_edges"],
            "walwa_samsaya_edges": walwa_cov["samsaya_edges"],
        },
        "stage_2_after_nididhyasana_promotion": {
            "nodes": final_nodes,
            "edges": final_edges,
            "promoted_vyapti": promoted,
        },
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
