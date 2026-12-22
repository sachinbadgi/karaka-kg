"""Tests for pure G_runtime commitment primitives and G_memory node/edge contract integration."""

import networkx as nx
import pytest

from karaka_kg.commitment import (
    ContextEnvelope,
    StateLedger,
    check_connectivity,
    enforce_priority_budget,
    evaluate_bounded_loop,
    sever_execution_cycles,
    validate_flow_conservation,
)
from karaka_kg.schema.contracts import AdhikaraNodeContract, BadhaEdgeContract, MahavrataEdgeContract
from karaka_kg.schema.models import ContextPocket, RegisteredNode
from karaka_kg.store.graph_store import InMemoryGraphStore


def test_context_envelope_priority_drop_protects_global_invariants():
    env = ContextEnvelope(
        global_invariants={"mahavrata": ["ahimsa"]},
        edge_payload={"task": "verify"},
        local_scratchpad={"noise": "x" * 200, "important": "keep"},
    )
    trimmed, dropped = enforce_priority_budget(env, max_tokens=20, drop_order=["noise"])
    assert trimmed and dropped == ["noise"]
    assert env.global_invariants == {"mahavrata": ["ahimsa"]}
    assert "important" in env.local_scratchpad
    nxt = env.create_downstream_envelope()
    assert nxt.global_invariants == {"mahavrata": ["ahimsa"]}
    assert nxt.local_scratchpad == {}


def test_context_envelope_raises_if_payload_exceeds_budget():
    env = ContextEnvelope(global_invariants={"mahavrata": True}, edge_payload={"big": "y" * 400})
    with pytest.raises(ValueError, match="EDGE_BUDGET_EXCEEDED"):
        enforce_priority_budget(env, max_tokens=10)


def test_state_ledger_chain_and_explicit_hmac_keys():
    ledger = StateLedger()
    with pytest.raises(ValueError, match="Dummy or empty"):
        ledger.append_entry("a->b", "a", "b", "h1", source_key=" ", target_key="k2")
    b0 = ledger.append_entry("a->b", "a", "b", "h1", source_key="sec_a", target_key="sec_b")
    b1 = ledger.append_entry("b->c", "b", "c", "h2", source_key="sec_b", target_key="sec_c")
    assert b1.previous_hash == b0.block_hash
    assert ledger.verify_chain_integrity()
    assert ledger.verify_signatures(b0, source_key="sec_a", target_key="sec_b")
    assert not ledger.verify_signatures(b0, source_key="wrong")
    b0.payload_hash = "tampered"
    assert not ledger.verify_chain_integrity()


def test_sever_cycles_preserves_allows_cycle_memory_wheels():
    g = nx.DiGraph()
    g.add_edge("vrtti", "samskara", allows_cycle=True, priority=1)
    g.add_edge("samskara", "vrtti", allows_cycle=True, priority=1)
    g.add_edge("gen", "lint", allows_cycle=False, priority=10)
    g.add_edge("lint", "gen", allows_cycle=False, priority=1)
    severed = sever_execution_cycles(g)
    assert [(u, v) for u, v, _ in severed] == [("lint", "gen")]
    assert g.has_edge("vrtti", "samskara") and g.has_edge("samskara", "vrtti")


def test_bounded_loop_escalates_and_returns_badha_anti_pattern():
    g = nx.DiGraph()
    g.add_nodes_from(["gen", "lint", "human"])
    g.add_edge("gen", "lint", allows_cycle=False, priority=10)
    g.add_edge("lint", "gen", allows_cycle=False, priority=1)
    assert not evaluate_bounded_loop(g, ("lint", "gen"), current_attempt=2, max_attempts=3, supervisor_id="human")["escalated"]
    res = evaluate_bounded_loop(g, ("lint", "gen"), current_attempt=4, max_attempts=3, supervisor_id="human")
    assert res["escalated"] and res["escalation_edge"] == ("lint", "human")
    assert res["anti_patterns"][0]["polarity"] == "INHIBITORY"


def test_connectivity_and_flow_conservation():
    g = nx.DiGraph()
    g.add_node("s", node_type="source")
    g.add_node("m", node_type="transform")
    g.add_node("t", node_type="sink")
    g.add_edge("s", "m", weight=2.0)
    g.add_edge("m", "t", weight=2.0)
    assert check_connectivity(g) and validate_flow_conservation(g)
    g["m"]["t"]["weight"] = 1.0
    with pytest.raises(ValueError, match="FLOW_CONSERVATION_VIOLATED"):
        validate_flow_conservation(g)


def test_graph_store_enforces_adhikara_and_contract_vetoes():
    store = InMemoryGraphStore()
    tx = store.begin_tx()
    n1 = RegisteredNode("w1", "AdhikaraNode", {"id": "w1"}, {"patra": "w1"})
    n2 = RegisteredNode("act", "ActionNode", {"id": "act"}, {})
    with pytest.raises(ValueError, match="UPADHA_REQUIRED"):
        store.upsert_node(tx, n1, contract=AdhikaraNodeContract(), ctx={"upadha_passed": False})
    store.upsert_node(tx, n1, contract=AdhikaraNodeContract(), ctx={"upadha_passed": True})
    store.upsert_node(tx, n2, contract=AdhikaraNodeContract(), ctx={"upadha_passed": True})
    p_a = ContextPocket(sthala="org/a", kala="2026", patra="w1")
    p_b = ContextPocket(sthala="org/b", kala="2026", patra="w2")
    store.upsert_edge(tx, "VETO", "w1", "act", {"dharma_scope": "SADHARANA", "polarity": "INHIBITORY"}, pocket=p_a, contract=MahavrataEdgeContract())
    assert store.query_pocket(p_b).has_edge("w1", "act")
    with pytest.raises(ValueError, match="BADHA_IMMUTABLE"):
        store.upsert_edge(tx, "VETO", "w1", "act", {"polarity": "POSITIVE"}, pocket=p_a, contract=BadhaEdgeContract())
