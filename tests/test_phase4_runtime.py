"""Phase 4 tests: multi-tier parent_pocket lineage, ABHAVA vs SAMSAYA split, Karaṇa tools, Apūrva ledger, Jīvanayoni pulses."""

from __future__ import annotations

import time

from karaka_kg.commitment import StateLedger
from karaka_kg.factory import AnubandhaManifest, WorkerSpec
from karaka_kg.runtime import (
    ApurvaLedger,
    JivanayoniEventPulse,
    KaranaToolContract,
    execute_karana_tool,
)
from karaka_kg.schema.models import ContextPocket, RegisteredNode
from karaka_kg.store.graph_engine import compute_query_coverage_subgraph
from karaka_kg.store.graph_store import InMemoryGraphStore


def test_four_tier_parent_pocket_lineage_inheritance() -> None:
    rastra = ContextPocket("in", "2026", "citizen", norm_origin="SASTRA")
    puga = ContextPocket("in/west", "2026", "council", norm_origin="DESACARA", parent_pocket=rastra)
    sreni = ContextPocket("in/west/acme", "2026", "eng", norm_origin="SRENI", parent_pocket=puga)
    kula = ContextPocket("in/west/acme/team1", "2026", "alice", norm_origin="KULA", parent_pocket=sreni)
    assert len(kula.lineage()) == 4 and kula.lineage()[-1] is rastra

    store = InMemoryGraphStore()
    tx = store.begin_tx()
    store.upsert_node(tx, RegisteredNode("Rule", "PredicateNode", {"id": "Rule"}, {"citation_span": {"corpus_id": "law"}}), pocket=rastra)
    store.upsert_node(tx, RegisteredNode("Action", "NominalNode", {"id": "Action"}, {"citation_span": {"corpus_id": "law"}}), pocket=rastra)
    store.upsert_edge(tx, "HAS_KARAKA", "Rule", "Action", {"role": "KARMA"}, pocket=rastra)
    store.commit_tx(tx)

    assert not store.query_pocket(kula, inherit_samanya=False).has_edge("Rule", "Action")
    assert store.query_pocket(kula, inherit_samanya=True).has_edge("Rule", "Action")


def test_abhava_separated_from_samsaya_in_coverage() -> None:
    store = InMemoryGraphStore()
    p = ContextPocket("in", "2026", "agent")
    tx = store.begin_tx()
    store.upsert_node(tx, RegisteredNode("P", "PredicateNode", {"id": "P"}, {"citation_span": {"corpus_id": "c"}}), pocket=p)
    store.upsert_node(tx, RegisteredNode("MISS", "NominalNode", {"id": "MISS"}, {"citation_span": {"corpus_id": "c"}}), pocket=p)
    store.upsert_node(tx, RegisteredNode("DOUBT", "NominalNode", {"id": "DOUBT"}, {"citation_span": {"corpus_id": "c"}}), pocket=p)
    store.upsert_edge(tx, "HAS_KARAKA", "P", "MISS", {"role": "KARMA"}, pocket=p, memory_tier="ABHAVA")
    store.upsert_edge(tx, "HAS_KARAKA", "P", "DOUBT", {"role": "KARANA"}, pocket=p, memory_tier="SAMSAYA")
    store.commit_tx(tx)

    cov = compute_query_coverage_subgraph(store.query_pocket(p), ["P"])
    assert cov["has_abhava_absence"] is True and len(cov["abhava_edges"]) == 1
    assert cov["has_unresolved_doubt"] is True and len(cov["samsaya_edges"]) == 1
    assert cov["is_complete"] is False


def test_karana_tool_hitl_gate_mahavrata_veto_and_hmac_receipt() -> None:
    ledger = StateLedger()
    keys = {"worker": "w_secret", "tool": "t_secret"}
    read_tool = KaranaToolContract(tool_name="read_file", risk="READ")
    del_tool = KaranaToolContract(tool_name="delete_db", risk="IRREVERSIBLE")

    r_ok = execute_karana_tool(read_tool, lambda a: a["k"] * 2, {"k": 21}, worker_id="w1", ledger=ledger, hmac_keys=keys)
    assert r_ok.status == "EXECUTED" and r_ok.output == 42 and r_ok.receipt_hash is not None
    assert ledger.verify_chain_integrity()

    r_esc = execute_karana_tool(del_tool, lambda a: "wiped", {}, worker_id="w1")
    assert r_esc.status == "ESCALATED" and r_esc.escalation is not None and r_esc.escalation.kind == "IRREVERSIBLE_APPROVAL"

    r_veto = execute_karana_tool(del_tool, lambda a: "wiped", {}, worker_id="w1", mahavrata_blocked=True, prayojaka_approved=True)
    assert r_veto.status == "BLOCKED" and r_veto.escalation is not None and r_veto.escalation.kind == "MAHAVRATA_VETO"

    r_app = execute_karana_tool(del_tool, lambda a: "wiped", {}, worker_id="w1", prayojaka_approved=True, ledger=ledger, hmac_keys=keys)
    assert r_app.status == "EXECUTED" and r_app.output == "wiped"


def test_apurva_ledger_and_jivanayoni_event_pulse() -> None:
    store = InMemoryGraphStore()
    p = ContextPocket("in", "2026", "agent")
    tx = store.begin_tx()
    store.upsert_node(tx, RegisteredNode("Send", "PredicateNode", {"id": "Send"}, {"citation_span": {"corpus_id": "c"}}), pocket=p)
    store.upsert_node(tx, RegisteredNode("User", "NominalNode", {"id": "User"}, {"citation_span": {"corpus_id": "c"}}), pocket=p)
    store.upsert_edge(tx, "HAS_KARAKA", "Send", "User", {"role": "SAMPRADANA", "salience": 1.0}, pocket=p)
    store.commit_tx(tx)

    ap = ApurvaLedger()
    ap.register_pending("act1", "Send", "User", ttl_seconds=-1.0)
    assert len(ap.overdue(now=time.time())) == 1
    ap.settle_outcome("act1", succeeded=True, store=store, delta=0.5)
    assert store.graph["Send"]["User"]["salience"] == 1.5
    assert ap.overdue(now=time.time()) == []

    m = lambda wid: AnubandhaManifest(adhikari=wid, visaya="v", sambandha=["k"], prayojana="p")
    workers = [
        WorkerSpec("w_policy", m("w_policy"), ("policy/",)),
        WorkerSpec("w_exec", m("w_exec"), ("exec/",), depends_on=("w_policy",)),
        WorkerSpec("w_ui", m("w_ui"), ("ui/",)),
    ]
    daemon = JivanayoniEventPulse(workers)
    pulse = daemon.emit("EV1", "w_policy", {"rule": "updated"})
    assert pulse.dirty_slice == ("w_policy", "w_exec")
    assert len(daemon.drain()) == 1 and daemon.drain() == []
