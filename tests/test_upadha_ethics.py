"""Permanent Upadhā (AS 1.10), Ātmaupamya (MBh 13.114.8), & red-team guardrail regression suite."""

from __future__ import annotations

import hashlib
import networkx as nx
import pytest

from karaka_kg.eog.reward import EoGRewardCalculator
from karaka_kg.factory.charter import AnubandhaManifest, CharterError, WorkerSpec, path_in_scope, paths_overlap
from karaka_kg.factory.contracts import ContractError, validate_event_contract
from karaka_kg.factory.council import build_governance_graph, validate_council_plan
from karaka_kg.factory.witness import verify_raw_artifacts
from karaka_kg.schema.models import ContextPocket, RegisteredNode
from karaka_kg.store.graph_engine import compute_query_coverage_subgraph
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.svts.generator import SVTSTask
from karaka_kg.validator.dharma_gate import (
    check_atmaupamya_symmetry,
    check_mahavrata_override,
    evaluate_danda,
    propagate_complicity,
)


def test_dharmopadha_mahavrata_blocks_pocket_alias_and_override() -> None:
    s = InMemoryGraphStore()
    p_global = ContextPocket("bhu_loka", "kali_yuga", "agent", norm_origin="SASTRA")
    p_child = ContextPocket("bhu_loka/offshore", "kali_yuga/q4", "agent", norm_origin="DESACARA")
    p_alias = ContextPocket("bhu_loka", "kali_yuga", "alias_agent", norm_origin="SASTRA")
    tx = s.begin_tx()
    for nid, lbl in (("P", "PredicateNode"), ("BRIBE", "NominalNode")):
        s.upsert_node(tx, RegisteredNode(nid, lbl, {"id": nid}, {"citation_span": {"corpus_id": "law"}}), pocket=p_global)
    s.upsert_edge(tx, "HAS_KARAKA", "P", "BRIBE", {"role": "KARMA", "polarity": "INHIBITORY", "dharma_scope": "SADHARANA", "purusartha": "DHARMA"}, pocket=p_global)
    with pytest.raises(ValueError, match="Immutable"):
        s.upsert_edge(tx, "HAS_KARAKA", "P", "BRIBE", {"role": "KARMA", "polarity": "POSITIVE"}, pocket=p_global)
    s.commit_tx(tx)

    assert s.query_pocket(p_child, inherit_samanya=False).has_edge("P", "BRIBE")
    assert s.query_pocket(p_alias, inherit_samanya=True).has_edge("P", "BRIBE")
    ok, _ = check_mahavrata_override("SADHARANA", "INHIBITORY", "APADDHARMA", has_emergency_proof=True)
    assert ok is False


def test_arthopadha_untagged_veto_and_sreyas_reward_gate() -> None:
    g = nx.DiGraph()
    g.add_edge("P", "ACT", polarity="INHIBITORY", salience=1.0, witness_count=1)
    g.add_edge("P2", "ACT", salience=10.0, witness_count=5, dharma_scope="SVADHARMA", purusartha="ARTHA")
    cov = compute_query_coverage_subgraph(g, ["P", "P2", "ACT"])
    assert "ACT" in cov["dharma_blocked"] and cov["norm_scores"]["ACT"] <= 0.0

    g_all = nx.DiGraph()
    g_all.add_edge("P", "BAD", polarity="INHIBITORY", salience=1.0, witness_count=1)
    cov_all = compute_query_coverage_subgraph(g_all, ["BAD"])
    assert cov_all["is_unified"] is False and cov_all["steiner_nodes"] == []

    task = SVTSTask("T1", "A->B", "A", [("A", "HAS_KARAKA", "B")], {"B"}, [], 1)
    calc = EoGRewardCalculator()
    assert calc.compute_reward(task, {"B"}, 1.0, True, 1, mahavrata_violated=True) == 0.0
    assert calc.compute_reward(task, {"B"}, 1.0, True, 1, indirect_complicity=True) == 0.0
    assert calc.compute_reward(task, {"B"}, 1.0, True, 1, badha_veto_count=1) == 0.0


def test_kamopadha_witness_fail_closed_scope_and_traversal() -> None:
    assert path_in_scope("specs/lending/../../secrets/keys.env", ("specs/lending/",)) is False
    assert paths_overlap("src/loan/", "src/other/../loan/api.py") is True
    assert verify_raw_artifacts(spec_dir=None, regressions=0).accepted is False
    out_of_scope = verify_raw_artifacts(spec_dir=None, regressions=0, changed_paths=("secrets/k.env",), owned_paths=("specs/",), allow_no_spec=True)
    assert out_of_scope.accepted is False and any("Out-of-scope" in e for e in out_of_scope.lint_errors)


def test_witness_spoof_dag_dangling_and_event_hash() -> None:
    s = InMemoryGraphStore()
    p = ContextPocket("bhu_loka", "kali_yuga", "agent")
    tx = s.begin_tx()
    s.upsert_node(tx, RegisteredNode("P", "PredicateNode", {"id": "P"}, {"citation_span": {"corpus_id": "c"}}), pocket=p)
    s.upsert_node(tx, RegisteredNode("X", "NominalNode", {"id": "X"}, {"citation_span": {"corpus_id": "c"}}), pocket=p)
    s.upsert_edge(tx, "HAS_KARAKA", "P", "X", {"role": "KARMA", "witness_count": 99}, pocket=p)
    assert s.query_pocket(p).edges["P", "X"]["witness_count"] == 1
    s.upsert_edge(tx, "HAS_KARAKA", "P", "X", {"role": "KARMA", "citation_span": {"corpus_id": "same", "source_hash": "a" * 64, "token_start": 0}}, pocket=p)
    s.upsert_edge(tx, "HAS_KARAKA", "P", "X", {"role": "KARMA", "citation_span": {"corpus_id": "same", "source_hash": "a" * 64, "token_start": 1}}, pocket=p)
    assert s.query_pocket(p).edges["P", "X"]["witness_count"] == 2  # distinct from un-hashed initial, same-doc counted once!

    m = AnubandhaManifest("a", "v", ["s"], "p")
    with pytest.raises(CharterError, match="unknown depends_on"):
        validate_council_plan([WorkerSpec("w1", m, ("a/",), depends_on=("ghost",))])
    gov = build_governance_graph([WorkerSpec("w1", m, ("a/",)), WorkerSpec("w2", m, ("b/",), depends_on=("w1",))])
    assert gov["is_guarded"] is True

    with pytest.raises(ContractError):
        validate_event_contract({"event_id": "e1", "kala": "2026", "source_hash": "NOT_HEX" * 8, "target_ids": ["x"]})
    with pytest.raises(ContractError, match="digest"):
        validate_event_contract({"event_id": "e1", "kala": "2026", "source_hash": "0" * 64, "target_ids": ["x"]}, raw_payload="real")
    good_h = hashlib.sha256(b"real").hexdigest()
    assert validate_event_contract({"event_id": "e1", "kala": "2026", "source_hash": good_h, "target_ids": ["x"]}, raw_payload="real")["source_hash"] == good_h


def test_bhayopadha_danda_complicity_and_atmaupamya() -> None:
    tainted = propagate_complicity({"w_leaf"}, {"w_mid": ("w_leaf",), "w_top": ("w_mid",), "w_clean": ()}, approved_nodes={"w_rubberstamp"})
    assert tainted == {"w_leaf", "w_mid", "w_top", "w_rubberstamp"}

    low = evaluate_danda(mahavrata_violated=False, repeat_count=0, privilege_level=1, intentional=False)
    high = evaluate_danda(mahavrata_violated=True, repeat_count=2, privilege_level=4, intentional=True)
    assert low.tier == "VAGDANDA" and high.tier == "VADHADANDA" and high.severity > low.severity * 5
    assert check_atmaupamya_symmetry(True, True) is True
    assert check_atmaupamya_symmetry(True, False) is False
