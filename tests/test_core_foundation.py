"""Core foundation tests for karaka-kg ported building blocks and Doc 1-3 blueprints."""

import pytest

from karaka_kg.eog.reward import EoGRewardCalculator
from karaka_kg.schema.models import CitationSpan, TypeRegistry
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.store.graph_engine import CycleDetectedError, build_kg, compute_query_coverage_subgraph, validate_entity_fsm
from karaka_kg.svts.generator import NetworkXMicroReader, SVTSGenerator
from karaka_kg.svts.spec_emitter import emit_svts_specs


def test_node_registry_deterministic_ids_and_nfc():
    reg = NodeRegistry(
        sutra_catalog={"1.4.54": {"text_iast": "svatantraḥ kartā"}},
        dhatu_catalog={"01.0001": {"root_iast": "bhū"}},
    )
    span = CitationSpan(corpus_id="gita", source_hash="abc123", line_range="1.1", token_start=0, token_end=1)
    n1 = reg.register_nominal(span, "rāmaḥ", "rāma", "V1_PRATHAMA", "EKAVACANA", "PUM")
    n2 = reg.register_nominal(span, "rāmaḥ", "ra\u0304ma", "V1_PRATHAMA", "EKAVACANA", "PUM")
    assert n1.node_id == n2.node_id
    assert n1.node_id.startswith("NominalNode:")

    p1 = reg.register_predicate(span, "bhavati", "bhū", "01.0001", "LAT", "KARTARI", "PRATHAMA_PURUSHA", "EKAVACANA")
    assert p1.node_id.startswith("PredicateNode:")

    with pytest.raises(ValueError, match="Unknown Dhatupatha code"):
        reg.register_predicate(span, "x", "x", "99.9999", "LAT", "KARTARI", "PRATHAMA_PURUSHA", "EKAVACANA")


def test_graph_engine_dag_and_fsm_liveness():
    with pytest.raises(CycleDetectedError):
        build_kg([{"id": "A"}, {"id": "B"}], [{"source": "A", "target": "B"}, {"source": "B", "target": "A"}])

    res = validate_entity_fsm(
        states=["INGEST", "MAP_PROPOSAL", "STAGE_REGISTRY", "VALIDATE_GATES", "COMMIT_MICRO"],
        transitions=[
            ("INGEST", "MAP_PROPOSAL"),
            ("MAP_PROPOSAL", "STAGE_REGISTRY"),
            ("STAGE_REGISTRY", "VALIDATE_GATES"),
            ("VALIDATE_GATES", "COMMIT_MICRO"),
        ],
        terminal_state="COMMIT_MICRO",
    )
    assert res["is_live"] is True
    assert res["unknown_states"] == []

    # Disconnected islands -> is_unified=False; bridged -> is_unified=True & Steiner Tree covers all seeds
    g_disc = build_kg([{"id": "Rama"}, {"id": "Ayodhya"}, {"id": "Treta"}], [{"source": "Rama", "target": "Ayodhya"}])
    cov_disc = compute_query_coverage_subgraph(g_disc, ["Rama", "Ayodhya", "Treta"])
    assert cov_disc["is_unified"] is False
    assert cov_disc["coverage_ratio"] < 1.0

    g_conn = build_kg(
        [{"id": "Rama"}, {"id": "Ayodhya"}, {"id": "Treta"}],
        [{"source": "Rama", "target": "Ayodhya"}, {"source": "Rama", "target": "Treta"}],
    )
    cov_conn = compute_query_coverage_subgraph(g_conn, ["Rama", "Ayodhya", "Treta"])
    assert cov_conn["is_unified"] is True
    assert cov_conn["coverage_ratio"] == 1.0
    assert set(["Rama", "Ayodhya", "Treta"]).issubset(set(cov_conn["steiner_nodes"]))


def test_svts_generator_and_eog_reward():
    g_macro = TypeRegistry()
    span = {"corpus_id": "gita", "line_range": "1.1", "token_start": 0, "token_end": 1}
    g_micro = build_kg(
        nodes=[
            {"id": "P1", "label": "PredicateNode"},
            {"id": "N1", "label": "NominalNode"},
            {"id": "N2", "label": "NominalNode"},
        ],
        edges=[
            {
                "source": "P1",
                "target": "N1",
                "rel_type": "HAS_KARAKA",
                "verification_status": "VERIFIED",
                "citation_span": span,
            },
            {
                "source": "N1",
                "target": "N2",
                "rel_type": "HAS_SAMBANDHA",
                "verification_status": "VERIFIED",
                "citation_span": span,
            },
        ],
    )
    gen = SVTSGenerator(g_macro=g_macro, g_micro=NetworkXMicroReader(g_micro))
    task = gen.synthesize_task("T1", "P1", target_hops=2)
    assert task.hop_count == 2
    assert task.target_node_ids == {"N2"}

    calc = EoGRewardCalculator()
    assert calc.compute_reward(task, {"N2"}, valid_hop_ratio=1.0, citation_verified=True, num_steps=2) == 1.0
    assert calc.compute_reward(task, {"WRONG"}, valid_hop_ratio=0.5, citation_verified=False, num_steps=4) < 0.2

    specs = emit_svts_specs(g_micro, domain="GitaKaraka")
    assert any(n["id"] == "Ep_P1" and n["type"] == "ApiEndpointState" for n in specs["how"]["nodes"])
    assert any(n["id"] == "Req_P1" and n["type"] == "Requirement" for n in specs["what"]["nodes"])
    assert len(specs["what"]["bindings"]) == 3
