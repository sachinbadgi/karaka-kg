"""Tests for self-contained DRY Node/Edge behavioral contracts (zero global registry)."""

from karaka_kg.schema.contracts import (
    AdhikaraNodeContract,
    BadhaEdgeContract,
    BaseEdgeContract,
    BaseNodeContract,
    EdgeBehavior,
    MahavrataEdgeContract,
    NodeBehavior,
)
from karaka_kg.schema.models import ContextPocket


def test_protocols_satisfied_without_global_registry():
    assert isinstance(BaseNodeContract(), NodeBehavior)
    assert isinstance(AdhikaraNodeContract(), NodeBehavior)
    assert isinstance(BaseEdgeContract(), EdgeBehavior)
    assert isinstance(BadhaEdgeContract(), EdgeBehavior)
    assert isinstance(MahavrataEdgeContract(), EdgeBehavior)


def test_base_node_contract_provenance_and_fsm():
    node = BaseNodeContract(
        allowed_states=frozenset({"STAGED", "VERIFIED", "REJECTED"}),
        transitions={"STAGED": frozenset({"VERIFIED", "REJECTED"}), "VERIFIED": frozenset()},
    )
    ok, msg = node.check_admit({})
    assert not ok and "PROVENANCE_REQUIRED" in msg
    assert node.check_admit({"citation_span": {"source_hash": "abc"}})[0]
    assert node.can_transition("STAGED", "VERIFIED")[0]
    assert not node.can_transition("VERIFIED", "STAGED")[0]
    assert not node.can_transition("STAGED", "BOGUS")[0]


def test_adhikara_node_requires_upadha_vetting():
    node = AdhikaraNodeContract()
    ok, msg = node.check_admit({"patra": "worker_a"}, ctx={"upadha_passed": False})
    assert not ok and "UPADHA_REQUIRED" in msg
    assert node.check_admit({"patra": "worker_a"}, ctx={"upadha_passed": True})[0]


def test_badha_and_mahavrata_edge_contracts_reuse_shared_base():
    pocket = ContextPocket(sthala="bhu_loka/pune", kala="kali_yuga/2026", patra="agent_a")
    allowed = frozenset({pocket.key()})
    base = BaseEdgeContract()
    badha = BadhaEdgeContract()
    mv = MahavrataEdgeContract()

    # Shared witness dedup inherited identically across base & subclasses
    cnt, wids = mv.merge_witness({}, {"citation_span": {"source_hash": "h1"}})
    assert (cnt, wids) == (1, ["h1"])
    cnt2, wids2 = mv.merge_witness({"witness_count": cnt, "witness_ids": wids}, {"citation_span": {"source_hash": "h1"}})
    assert (cnt2, wids2) == (1, ["h1"])
    cnt3, wids3 = mv.merge_witness({"witness_count": cnt2, "witness_ids": wids2}, {"citation_span": {"source_hash": "h2"}})
    assert (cnt3, wids3) == (2, ["h1", "h2"])

    # Immutable veto overwrite guard
    assert not badha.can_write({"polarity": "INHIBITORY"}, {"polarity": "POSITIVE"})[0]
    assert not mv.can_write({"polarity": "INHIBITORY"}, {"polarity": "POSITIVE"})[0]
    assert badha.can_write({"polarity": "INHIBITORY"}, {"polarity": "INHIBITORY"})[0]

    # Scope matching vs YS 2.31 unconditional applicability
    assert not base.applies_to(pocket, "other|pocket|key", allowed)
    assert not badha.applies_to(pocket, "other|pocket|key", allowed)
    assert mv.applies_to(pocket, "other|pocket|key", allowed)

    # Shared decay & G_runtime bounds
    assert base.decay(2.0, 0.5) == 1.0
    assert BaseEdgeContract(allows_cycle=True, priority=5, temporal_bound_ms=500, token_capacity=2000).allows_cycle is True
