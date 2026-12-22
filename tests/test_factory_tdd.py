"""Tests for integrated karaka_kg.factory orchestration layer (zero symphony_svts dependency)."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict

import pytest

from karaka_kg.factory import (
    AnubandhaManifest,
    CharterError,
    PanchangaCharter,
    WorkerSpec,
    build_governance_graph,
    build_worker_context,
    compute_dirty_slice,
    run_council_wave,
    validate_council_plan,
    verify_raw_artifacts,
)
from karaka_kg.schema.models import ContextPocket, RegisteredNode
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.svts.bridge_runner import run_vision_to_specs
from karaka_kg.factory.contracts import HarnessRegistry


def _valid_charter_kwargs() -> Dict[str, Any]:
    return {
        "wave_id": "WAVE_1_LENDING",
        "arambhopaya": "BIAN CorporateLoan + FIBO Collateral eligibility slice",
        "purusa_dravya": ["muse-glimmer-1.5", "karaka-kg", "svts_core"],
        "desa_kala_vibhaga": "in/mh|2026-Q4|corp_bank",
        "vinipata_pratikara": "Escalate SAMSAYA/BADHA to human Raja; rollback on regression",
        "karya_siddhi": "strict lint == [] and 0 regressions",
    }


def _worker_manifest(adhikari: str = "spec_worker", visaya: str = "lending") -> Dict[str, Any]:
    return {
        "adhikari": adhikari,
        "visaya": visaya,
        "sambandha": ["karaka-kg"],
        "prayojana": "Emit strict-lint-passing specs",
    }


def test_panchanga_charter_and_anubandha_manifest_validation() -> None:
    charter = PanchangaCharter(**_valid_charter_kwargs())
    assert charter.wave_id == "WAVE_1_LENDING"
    with pytest.raises(CharterError):
        PanchangaCharter(**{**_valid_charter_kwargs(), "vinipata_pratikara": ""})

    manifest = AnubandhaManifest(**_worker_manifest())
    assert manifest.adhikari == "spec_worker"
    with pytest.raises(CharterError):
        AnubandhaManifest(adhikari="x", visaya="", sambandha=[], prayojana="ok")


def test_tirodhana_minimal_context_slice_and_anugraha_escalation() -> None:
    store = InMemoryGraphStore()
    p_lending = ContextPocket(sthala="in/mh", kala="2026-Q4", patra="corp_bank")
    p_secret = ContextPocket(sthala="us/ny", kala="2026-Q4", patra="private_wealth")
    tx = store.begin_tx()
    store.upsert_node(tx, RegisteredNode("Loan", "PredicateNode", {"id": "Loan"}, {"citation_span": {"corpus_id": "bian"}}), pocket=p_lending)
    store.upsert_node(tx, RegisteredNode("Coll", "NominalNode", {"id": "Coll"}, {"citation_span": {"corpus_id": "fibo"}}), pocket=p_lending)
    store.upsert_edge(tx, "HAS_KARAKA", "Loan", "Coll", {"role": "KARMA"}, pocket=p_lending)
    store.upsert_edge(tx, "HAS_KARAKA", "Loan", "Coll", {"role": "KARMA"}, pocket=p_lending)
    store.upsert_node(tx, RegisteredNode("SecretVault", "NominalNode", {"id": "SecretVault"}, {"citation_span": {"corpus_id": "pw"}}), pocket=p_secret)
    store.upsert_edge(tx, "HAS_KARAKA", "Loan", "SecretVault", {"role": "KARMA"}, pocket=p_secret, memory_tier="PRAMA")
    store.commit_tx(tx)

    worker = WorkerSpec("w_spec", AnubandhaManifest(**_worker_manifest()), ("specs/lending/",), pocket=p_lending, seed_nodes=("Loan",))
    bundle = build_worker_context(store, worker, requested_paths=("specs/lending/what.yaml",), min_witness_depth=2)
    assert "SecretVault" not in bundle.nodes
    assert "Loan" in bundle.nodes and "Coll" in bundle.nodes
    assert bundle.escalations == []

    bad_bundle = build_worker_context(store, worker, requested_paths=("secrets/keys.env",), min_witness_depth=2)
    assert any(e.kind == "OUT_OF_SCOPE" for e in bad_bundle.escalations)


def test_council_enforces_max_4_workers_disjoint_paths_and_dominators() -> None:
    def _mk(wid: str, path: str, deps: tuple[str, ...] = ()) -> WorkerSpec:
        return WorkerSpec(wid, AnubandhaManifest(**_worker_manifest(wid)), (path,), depends_on=deps)

    with pytest.raises(CharterError, match="MAX_WORKERS"):
        validate_council_plan([_mk(f"w{i}", f"dir{i}/") for i in range(5)])

    with pytest.raises(CharterError, match="overlap"):
        validate_council_plan([_mk("w1", "src/loan/"), _mk("w2", "src/loan/api.py")])

    with pytest.raises(ValueError, match="cycle"):
        validate_council_plan([_mk("w1", "a/", ("w2",)), _mk("w2", "b/", ("w1",))])

    gov = build_governance_graph([_mk("w1", "a/"), _mk("w2", "b/", ("w1",))])
    assert gov["is_guarded"] is True
    assert gov["order"] == ["w1", "w2"]


def test_mid_flight_udbodhaka_event_isolates_only_dirty_subgraph() -> None:
    plan = [
        WorkerSpec("w_policy", AnubandhaManifest(**_worker_manifest("p")), ("policy/",)),
        WorkerSpec("w_spec", AnubandhaManifest(**_worker_manifest("s")), ("spec/",), depends_on=("w_policy",)),
        WorkerSpec("w_ui_theme", AnubandhaManifest(**_worker_manifest("u")), ("theme/",)),
    ]
    assert compute_dirty_slice(plan, impacted_worker_id="w_policy") == ["w_policy", "w_spec"]


def test_independent_witness_ignores_worker_prose_and_runs_strict_lint(tmp_path: Path) -> None:
    bad_dir = tmp_path / "bad_specs"
    bad_dir.mkdir()
    (bad_dir / "what.yaml").write_text("domain: Bad\nnodes:\n  - id: R1\n    type: Rule\nedges: []\nbindings: []\n")
    res_bad = verify_raw_artifacts(spec_dir=bad_dir, regressions=0, worker_claim="100% passing!")
    assert res_bad.accepted is False
    assert res_bad.lint_errors

    good_dir = tmp_path / "good_specs"
    run_vision_to_specs(
        {
            "domain": "Wave1Lending",
            "kala": "2026-Q4",
            "entities": [{"id": "CorporateLoan", "label": "PredicateNode", "allowed_roles": ["APPROVER"]}, {"id": "Coll", "label": "NominalNode"}],
            "relations": [{"src": "CorporateLoan", "dst": "Coll", "role": "KARMA", "adhikara": "APPROVER", "witness_count": 2}],
            "lifecycle": {"states": ["DRAFT", "APPROVED"], "transitions": {"Ep_CorporateLoan": {"from": "DRAFT", "to": "APPROVED"}}},
        },
        good_dir,
    )
    res_good = verify_raw_artifacts(spec_dir=good_dir, regressions=0, worker_claim="irrelevant")
    assert res_good.accepted is True
    assert res_good.lint_errors == []


def test_end_to_end_council_wave_with_reused_harness_registry(tmp_path: Path) -> None:
    class _FakeSensor:
        def sense(self, payload: Any) -> Dict[str, Any]:
            return {
                "event_id": "CIRC_01",
                "kala": "2027-Q1",
                "source_hash": hashlib.sha256(str(payload).encode()).hexdigest(),
                "target_ids": ["Coll"],
                "relations": [{"src": "CorporateLoan", "dst": "Coll", "role": "BADHA_VETO", "polarity": "INHIBITORY"}],
            }

    reg = HarnessRegistry()
    reg.register("sensor", _FakeSensor(), name="rbi")
    charter = PanchangaCharter(**_valid_charter_kwargs())
    brief = {
        "domain": "Wave1Bank",
        "kala": "2026-Q4",
        "entities": [{"id": "CorporateLoan", "label": "PredicateNode", "allowed_roles": ["APPROVER"]}, {"id": "Coll", "label": "NominalNode"}],
        "relations": [{"src": "CorporateLoan", "dst": "Coll", "role": "KARMA", "adhikara": "APPROVER", "witness_count": 2}],
        "lifecycle": {"states": ["DRAFT", "APPROVED"], "transitions": {"Ep_CorporateLoan": {"from": "DRAFT", "to": "APPROVED"}}},
    }
    workers = [WorkerSpec("w_spec", AnubandhaManifest(**_worker_manifest("s")), ("specs/",))]
    out = run_council_wave(charter, workers, reg, brief, tmp_path / "wave1", event_payload=("rbi", "LTV 70%"))
    assert out["accepted"] is True
    assert out["governance"]["is_guarded"] is True
    assert out["pipeline"]["event"]["kala"] == "2027-Q1"
    assert out["witness"].accepted is True
