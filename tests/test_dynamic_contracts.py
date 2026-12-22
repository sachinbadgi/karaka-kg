"""Tests for dynamic black-box plugin contracts and monotone ratchet runner."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict

import pytest

from karaka_kg.factory.contracts import (
    ContractError,
    HarnessRegistry,
    run_dynamic_pipeline,
)


def _base_brief() -> Dict[str, Any]:
    return {
        "domain": "DynamicBank",
        "kala": "2026-Q4",
        "entities": [
            {"id": "CorporateLoan", "label": "PredicateNode", "allowed_roles": ["APPROVER"]},
            {"id": "Collateral", "label": "NominalNode"},
        ],
        "relations": [
            {"src": "CorporateLoan", "dst": "Collateral", "role": "KARMA", "adhikara": "APPROVER", "witness_count": 2},
        ],
        "lifecycle": {"states": ["DRAFT", "APPROVED"], "transitions": {"Ep_CorporateLoan": {"from": "DRAFT", "to": "APPROVED"}}},
    }


class _MockVision:
    def __init__(self, brief: Dict[str, Any]) -> None:
        self._brief = brief

    def decompose(self, raw_input: Any) -> Dict[str, Any]:
        return {**self._brief, "domain": str(raw_input)}


class _RegulatorySensor:
    def sense(self, payload: Any) -> Dict[str, Any]:
        digest = hashlib.sha256(str(payload["text"]).encode("utf-8")).hexdigest()
        return {
            "event_id": payload["id"],
            "kala": payload["epoch"],
            "source_hash": digest,
            "target_ids": ["Collateral"],
            "relations": [{"src": "CorporateLoan", "dst": "Collateral", "role": "BADHA_VETO", "polarity": "INHIBITORY", "sutra_ref": "REG_LTV_70"}],
        }


class _MockBuilder:
    def __init__(self, label: str) -> None:
        self.label = label

    def build(self, spec_report: Dict[str, Any]) -> Dict[str, Any]:
        return {"builder": self.label, "green": True, "files": spec_report["files"]}


class _MockWitness:
    def __init__(self, ok: bool, regressions: int = 0) -> None:
        self._ok = ok
        self._regressions = regressions

    def verify(self, spec_report: Dict[str, Any], build_report: Dict[str, Any]) -> Dict[str, Any]:
        return {"ok": self._ok, "regressions": self._regressions}


def test_registry_swaps_outer_implementations_dynamically(tmp_path: Path) -> None:
    promoted = []
    reg = HarnessRegistry(post_hooks=[lambda res: promoted.append(res["build"]["builder"])])
    reg.register("vision", _MockVision(_base_brief()))
    reg.register("builder", _MockBuilder("agent_alpha"))
    reg.register("witness", _MockWitness(ok=True, regressions=0))

    r1 = run_dynamic_pipeline(reg, "Wave1Loan", tmp_path / "w1")
    assert r1["accepted"] is True
    assert r1["build"]["builder"] == "agent_alpha"

    # Swap builder implementation dynamically with zero core changes
    reg.register("builder", _MockBuilder("local_muse_glimmer"))
    r2 = run_dynamic_pipeline(reg, "Wave1Loan", tmp_path / "w2")
    assert r2["accepted"] is True
    assert promoted == ["agent_alpha", "local_muse_glimmer"]


def test_udbodhaka_event_injects_new_kala_epoch_and_witness_ratchet_blocks_regression(tmp_path: Path) -> None:
    promoted = []
    reg = HarnessRegistry(post_hooks=[lambda res: promoted.append(res["event"]["event_id"])])
    reg.register("sensor", _RegulatorySensor(), name="rbi_circular")
    reg.register("builder", _MockBuilder("coder_v2"))
    reg.register("witness", _MockWitness(ok=True, regressions=1))  # regression must block!

    res = run_dynamic_pipeline(
        reg,
        _base_brief(),
        tmp_path / "evt",
        event_payload=("rbi_circular", {"id": "CIRC_2027_01", "epoch": "2027-Q1", "text": "LTV cap 70%"}),
    )
    assert res["accepted"] is False
    assert promoted == []
    assert res["event"]["kala"] == "2027-Q1"
    assert res["spec"]["coverage"]["badha_vetoes"]


def test_registry_and_contract_validators_reject_invalid_plugins(tmp_path: Path) -> None:
    reg = HarnessRegistry()
    with pytest.raises(ContractError):
        reg.register("vision", object())
    with pytest.raises(ContractError):
        reg.register("unknown", object())
    with pytest.raises(ContractError):
        run_dynamic_pipeline(reg, {"domain": "MissingEntities"}, tmp_path / "bad")

    class _BadSensor:
        def sense(self, payload: Any) -> Dict[str, Any]:
            return {"event_id": "E1", "kala": "2027-Q1", "source_hash": "not-sha256", "target_ids": ["X"]}

    reg.register("sensor", _BadSensor(), name="bad")
    with pytest.raises(ContractError):
        run_dynamic_pipeline(reg, _base_brief(), tmp_path / "badsens", event_payload=("bad", {}))
