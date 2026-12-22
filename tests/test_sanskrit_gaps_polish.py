"""Tests for remaining Sanskrit concepts polish: Upādhi, Samanvaya, Icchā, upward appeal chain, and VIPARYAYA tier."""

from __future__ import annotations

from karaka_kg.factory.context_gate import build_appeal_chain
from karaka_kg.orchestrator.pipeline import KarakaPipelineOrchestrator
from karaka_kg.runtime import KaranaToolContract, execute_karana_tool
from karaka_kg.schema.models import ContextPocket, MemoryTier, RegisteredNode
from karaka_kg.schema.registry import NodeRegistry
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.validator.nyaya_logic import reconcile_samanvaya


def test_upadhi_blocks_overgeneralized_vyapti_promotion() -> None:
    store = InMemoryGraphStore()
    p1 = ContextPocket("in/mh", "2026", "a")
    p2 = ContextPocket("in/ka", "2026", "b")
    tx = store.begin_tx()
    span = {"corpus_id": "c"}
    for idx, pkt in enumerate((p1, p2)):
        store.upsert_node(tx, RegisteredNode(f"P{idx}", "PredicateNode", {"i": idx}, {"lemma": "smoke", "citation_span": span}), pocket=pkt)
        store.upsert_node(tx, RegisteredNode(f"N{idx}", "NominalNode", {"i": idx}, {"lemma": "fire", "citation_span": span}), pocket=pkt)
        store.upsert_edge(tx, "HAS_KARAKA", f"P{idx}", f"N{idx}", {"role": "KARMA"}, pocket=pkt, memory_tier="PRAMA")
    store.commit_tx(tx)

    orch = KarakaPipelineOrchestrator(None, NodeRegistry({}, {}), None, store)  # type: ignore[arg-type]
    # Without required upadhi tag on exemplars, promotion is blocked!
    assert orch.assimilate_vyapti_to_samanya(min_pockets=2, required_upadhi="wet_fuel") == []

    # Tagging the limiting condition allows scoped promotion recording upadhi
    tx2 = store.begin_tx()
    store.upsert_edge(tx2, "HAS_KARAKA", "P0", "N0", {"role": "KARMA", "upadhi": "wet_fuel"}, pocket=p1, memory_tier="PRAMA")
    store.commit_tx(tx2)
    promoted = orch.assimilate_vyapti_to_samanya(min_pockets=2, required_upadhi="wet_fuel")
    assert len(promoted) == 1 and promoted[0]["upadhi"] == "wet_fuel"


def test_samanvaya_reconciles_disjoint_scopes_and_flags_same_scope_conflict() -> None:
    ok = reconcile_samanvaya([
        {"pocket_key": "in/mh|2026|a", "polarity": "POSITIVE"},
        {"pocket_key": "us/ny|2026|b", "polarity": "INHIBITORY"},
    ])
    assert ok["status"] == "HARMONIZED" and ok["conflict_scopes"] == []

    conflict = reconcile_samanvaya([
        {"pocket_key": "in/mh|2026|a", "polarity": "POSITIVE"},
        {"pocket_key": "in/mh|2026|a", "polarity": "INHIBITORY"},
    ])
    assert conflict["status"] == "BADHA_REQUIRED" and conflict["conflict_scopes"] == ["in/mh|2026|a"]


def test_iccha_intent_gate_and_upward_appeal_chain() -> None:
    tool = KaranaToolContract(tool_name="send_email", risk="DRAFT", require_intent=True)
    esc = execute_karana_tool(tool, lambda a: "sent", {}, worker_id="w1")
    assert esc.status == "ESCALATED" and esc.escalation is not None and esc.escalation.kind == "ICCHA_MISSING"
    ok = execute_karana_tool(tool, lambda a: "sent", {}, worker_id="w1", intent="reply_invoice_42")
    assert ok.status == "EXECUTED" and ok.output == "sent"

    rastra = ContextPocket("in", "2026", "citizen", norm_origin="SASTRA")
    sreni = ContextPocket("in/acme", "2026", "eng", norm_origin="SRENI", parent_pocket=rastra)
    kula = ContextPocket("in/acme/team1", "2026", "alice", norm_origin="KULA", parent_pocket=sreni)
    chain = build_appeal_chain("w1", kula, "APPEAL", "disputed norm")
    assert [e.evidence["pocket_key"] for e in chain] == [kula.key(), sreni.key(), rastra.key()]
    assert "VIPARYAYA" in MemoryTier.__args__  # type: ignore[attr-defined]
