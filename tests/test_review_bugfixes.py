"""Regression tests for the 5 audit fixes: witness idempotency, multi-pocket SQLite, audit_log, Dhṛti, EoG gate, bridge guard, and dharma_blocked unity."""

from __future__ import annotations

from pathlib import Path
import networkx as nx

from karaka_kg.eog.reward import EoGRewardCalculator
from karaka_kg.schema.models import ContextPocket, RegisteredNode
from karaka_kg.store.graph_engine import compute_query_coverage_subgraph
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.svts.generator import SVTSTask
from karaka_kg.validator.citation_bridge import CorpusDocument


def test_witness_idempotency_multipocket_and_audit_sqlite(tmp_path: Path) -> None:
    store = InMemoryGraphStore()
    p1 = ContextPocket(sthala="in/mh", kala="2026", patra="alice")
    p2 = ContextPocket(sthala="us/ny", kala="2026", patra="alice")
    tx = store.begin_tx()
    store.upsert_node(tx, RegisteredNode("A", "PredicateNode", {"id": "A"}, {"citation_span": {"corpus_id": "c1"}}), pocket=p1)
    store.upsert_node(tx, RegisteredNode("B", "NominalNode", {"id": "B"}, {"citation_span": {"corpus_id": "c1"}}), pocket=p1)
    span_same = {"corpus_id": "doc1", "source_hash": "a" * 64, "line_range": "1", "token_start": 0}
    span_diff = {"corpus_id": "doc2", "source_hash": "b" * 64, "line_range": "1", "token_start": 0}
    store.upsert_edge(tx, "HAS_KARAKA", "A", "B", {"role": "KARMA", "citation_span": span_same}, pocket=p1)
    store.upsert_edge(tx, "HAS_KARAKA", "A", "B", {"role": "KARMA", "citation_span": span_same}, pocket=p1)
    assert store.query_pocket(p1).edges["A", "B"]["witness_count"] == 1  # Same witness is idempotent!
    store.upsert_edge(tx, "HAS_KARAKA", "A", "B", {"role": "KARMA", "citation_span": span_diff}, pocket=p1)
    assert store.query_pocket(p1).edges["A", "B"]["witness_count"] == 2  # Distinct witness increments!
    store.upsert_edge(tx, "HAS_KARAKA", "A", "B", {"role": "KARANA", "citation_span": span_diff}, pocket=p2)
    assert store.query_pocket(p1).edges["A", "B"]["role"] == "KARMA"  # Multi-pocket does not overwrite p1!
    assert store.query_pocket(p2).edges["A", "B"]["role"] == "KARANA"
    store.write_audit_log(tx, "clause_1", [({"role": "BAD"}, "G2_FAILED")])
    store.commit_tx(tx)

    db = tmp_path / "kg.db"
    store.save_sqlite(db)
    reloaded = InMemoryGraphStore.load_sqlite(db)
    assert reloaded.query_pocket(p1).edges["A", "B"]["role"] == "KARMA"
    assert reloaded.query_pocket(p2).edges["A", "B"]["role"] == "KARANA"
    assert len(reloaded.audit_log) == 1 and reloaded.audit_log[0]["clause_id"] == "clause_1"


def test_eog_citation_gate_zeroes_ungrounded_reward() -> None:
    task = SVTSTask(task_id="T1", query="A->B", seed_node_id="A", gold_path=["A", "B"], target_node_ids={"B"}, gold_citations=[], hop_count=1)
    calc = EoGRewardCalculator()
    assert calc.compute_reward(task, {"B"}, valid_hop_ratio=1.0, citation_verified=False, num_steps=1) == 0.0
    assert calc.compute_reward(task, {"B"}, valid_hop_ratio=1.0, citation_verified=True, num_steps=1) == 1.0


def test_citation_bridge_non_integer_line_range_returns_empty() -> None:
    doc = CorpusDocument("brief:demo", [["hello", "world"]])
    assert doc.slice_tokens("entity:1", 0, 0) == []
    assert doc.slice_tokens("1.1", 0, 0) == []
    assert doc.slice_tokens("1", 0, 0) == ["hello"]


def test_dharma_blocked_node_does_not_break_is_unified() -> None:
    g = nx.DiGraph()
    g.add_edge("P1", "SAFE_ACT", salience=1.0, witness_count=2, dharma_scope="SADHARANA", purusartha="DHARMA")
    g.add_edge("P1", "BRIBE", polarity="INHIBITORY", salience=1.0, witness_count=1, dharma_scope="SADHARANA", purusartha="DHARMA")
    cov = compute_query_coverage_subgraph(g, ["P1", "SAFE_ACT", "BRIBE"])
    assert "BRIBE" in cov["dharma_blocked"]
    assert cov["is_unified"] is True
    assert cov["coverage_ratio"] == 1.0
