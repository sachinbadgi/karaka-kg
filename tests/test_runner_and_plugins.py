"""Tests for SQLite StateLedger persistence, 4 starter Karaṇa plugins, and AgentRunner loop."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import pytest

from karaka_kg.commitment import StateLedger
from karaka_kg.runtime import (
    AgentRunner,
    StepProposal,
    build_default_plugins,
    make_read_file_plugin,
    make_search_files_plugin,
)


def test_state_ledger_sqlite_roundtrip_and_tamper_detection(tmp_path: Path) -> None:
    ledger = StateLedger()
    b0 = ledger.append_entry("a->b", "a", "b", "h1", source_key="sk_a", target_key="sk_b")
    ledger.append_entry("b->c", "b", "c", "h2", source_key="sk_b", target_key="sk_c")
    db = tmp_path / "ledger.db"
    ledger.save_sqlite(db)

    reloaded = StateLedger.load_sqlite(db)
    assert len(reloaded.blocks) == 2
    assert reloaded.verify_chain_integrity()
    assert reloaded.verify_signatures(reloaded.blocks[0], source_key="sk_a", target_key="sk_b")
    assert reloaded.blocks[0].block_hash == b0.block_hash

    reloaded.blocks[0].payload_hash = "tampered"
    assert not reloaded.verify_chain_integrity()


def test_read_and_search_plugins_block_path_traversal(tmp_path: Path) -> None:
    (tmp_path / "loan.py").write_text("LTV_CAP = 0.70\n", encoding="utf-8")
    read_p = make_read_file_plugin(tmp_path)
    search_p = make_search_files_plugin(tmp_path)

    assert "0.70" in read_p.fn({"path": "loan.py"})["content"]
    with pytest.raises(ValueError):
        read_p.fn({"path": "../secret.txt"})
    hits = search_p.fn({"query": "ltv_cap"})
    assert len(hits["hits"]) == 1 and hits["hits"][0]["path"] == "loan.py"


def test_runner_explore_only_task_skips_build(tmp_path: Path) -> None:
    (tmp_path / "policy.txt").write_text("MAX_LTV = 70%\n", encoding="utf-8")
    state_dir = tmp_path / "state"

    def planner(goal: str, history: List[Dict[str, Any]], step: int) -> StepProposal:
        if step == 0:
            return StepProposal(tool="search_files", args={"query": "MAX_LTV"})
        if step == 1:
            return StepProposal(tool="read_file", args={"path": "policy.txt"})
        return StepProposal(done=True, summary="Found MAX_LTV=70%")

    runner = AgentRunner(plugins=build_default_plugins(tmp_path), planner=planner, state_dir=state_dir)
    rep = runner.run("Check max LTV policy")
    assert rep.status == "COMPLETED"
    assert rep.ledger_blocks == 2 and rep.ledger_valid
    assert (state_dir / "kg.db").exists() and (state_dir / "ledger.db").exists()
    assert len(StateLedger.load_sqlite(state_dir / "ledger.db").blocks) == 2


def test_runner_software_enhancement_hitl_and_mahavrata_veto(tmp_path: Path) -> None:
    spec_dir = tmp_path / "out_specs"
    brief: Dict[str, Any] = {
        "domain": "LendingLTV",
        "kala": "2026-Q4",
        "entities": [{"id": "Loan", "label": "PredicateNode", "allowed_roles": ["OFFICER"]}, {"id": "LTV", "label": "NominalNode"}],
        "relations": [{"src": "Loan", "dst": "LTV", "role": "KARMA", "adhikara": "OFFICER", "witness_count": 2}],
        "lifecycle": {"states": ["DRAFT", "ACTIVE"], "transitions": {"Ep_Loan": {"from": "DRAFT", "to": "ACTIVE"}}},
    }

    def build_planner(goal: str, history: List[Dict[str, Any]], step: int) -> StepProposal:
        if step == 0:
            return StepProposal(tool="invoke_graph_harness", args={"brief": brief, "out_dir": str(spec_dir)}, intent="add_ltv_cap")
        return StepProposal(done=True, summary="Specs emitted and lint-clean")

    # 1. Without approval -> ESCALATED (no specs written!)
    r_esc = AgentRunner(plugins=build_default_plugins(tmp_path), planner=build_planner, approver=None).run("Add LTV cap")
    assert r_esc.status == "ESCALATED" and not spec_dir.exists()

    # 2. Under Mahāvrata veto -> BLOCKED even with approver returning True!
    r_veto = AgentRunner(plugins=build_default_plugins(tmp_path), planner=build_planner, approver=lambda *_: True).run(
        "Add LTV cap", mahavrata_blocked_tools=("invoke_graph_harness",)
    )
    assert r_veto.status == "BLOCKED" and not spec_dir.exists()

    # 3. With human Prayojaka approval -> EXECUTED, emits strict-lint specs, registers Apūrva & persists ledger!
    state_dir = tmp_path / "state"
    runner = AgentRunner(plugins=build_default_plugins(tmp_path), planner=build_planner, approver=lambda *_: True, state_dir=state_dir)
    r_ok = runner.run("Add LTV cap")
    assert r_ok.status == "COMPLETED" and r_ok.ledger_blocks == 1 and r_ok.ledger_valid
    assert r_ok.steps[0]["output"]["passed"] is True
    assert r_ok.steps[0]["output"]["lint_errors"] == []
    assert len(runner.apurva._records) == 1
    assert StateLedger.load_sqlite(state_dir / "ledger.db").verify_chain_integrity()


def test_run_pytest_plugin_executes_safely(tmp_path: Path) -> None:
    (tmp_path / "test_ok.py").write_text("def test_pass():\n    assert 2 + 2 == 4\n", encoding="utf-8")
    res = build_default_plugins(tmp_path)["run_pytest"].fn({"targets": ["test_ok.py"]})
    assert res["passed"] is True and res["returncode"] == 0
