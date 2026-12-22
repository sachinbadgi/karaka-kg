"""Tests for Step 1 (rejection loop, repair avoid_errors, VERIFIED>PROVISIONAL) and Step 2 (Pañcāvayava + Hetvābhāsa)."""

from __future__ import annotations

import json
import networkx as nx
import pytest

from karaka_kg.mapper.llm_mapper import LLMMapper
from karaka_kg.schema.models import TypeRegistry
from karaka_kg.svts.generator import NetworkXMicroReader, SVTSGenerator
from karaka_kg.validator.nyaya_logic import build_proof, classify_hetvabhasa


def test_llm_mapper_repair_preserves_avoid_errors() -> None:
    seen_prompts = []

    def _transport(prompt: str):
        seen_prompts.append(json.loads(prompt))
        if len(seen_prompts) == 1:
            return {"bad": True}
        return {"predicate": {}, "nominals": [], "candidate_edges": []}

    mapper = LLMMapper(transport=_transport, max_repairs=1)
    mapper.record_rejection("G2_CITATION_FAILED")
    out = mapper.map_clause({"clause_id": "c1"}, [])
    assert "candidate_edges" in out
    assert seen_prompts[0]["avoid_errors"] == ["G2_CITATION_FAILED"]
    assert seen_prompts[1]["avoid_errors"] == ["G2_CITATION_FAILED"]


def test_svts_generator_prefers_verified_over_higher_salience_provisional() -> None:
    g = nx.DiGraph()
    g.add_node("P1", label="PredicateNode")
    g.add_node("N_PROV", label="NominalNode")
    g.add_node("N_VER", label="NominalNode")
    g.add_edge("P1", "N_PROV", rel_type="HAS_KARAKA", verification_status="PROVISIONAL", salience=5.0, citation_span={"corpus_id": "c1"})
    g.add_edge("P1", "N_VER", rel_type="HAS_KARAKA", verification_status="VERIFIED", salience=1.0, citation_span={"corpus_id": "c2"})
    task = SVTSGenerator(TypeRegistry(), NetworkXMicroReader(g)).synthesize_task("T1", "P1", target_hops=1)
    assert task.target_node_ids == {"N_VER"}


def test_hetvabhasa_classification_and_pancavayava_proof() -> None:
    assert classify_hetvabhasa(
        is_contradicted=True,
        superseded_by_live_evidence=True,
        has_unproven_premise=True,
        has_counter_balanced_claim=True,
        is_ambiguous=True,
    ) == ["VIRUDDHA", "KALATITA", "SADHYASAMA", "PRAKARANASAMA", "SAVYABHICARA"]

    proof = build_proof(
        claim="Action requires approval",
        reason="It is marked IRREVERSIBLE",
        example="Any IRREVERSIBLE action pauses for rāja-nivedana",
        application="Sending external email is IRREVERSIBLE",
        fallacies=classify_hetvabhasa(),
    )
    rendered = proof.format()
    assert "Pratijñā: Action requires approval" in rendered
    assert "Nigamana: Therefore, Action requires approval" in rendered

    with pytest.raises(ValueError, match="Hetvābhāsa"):
        build_proof(claim="x", reason="y", example="z", application="w", fallacies=["PRAKARANASAMA"])
