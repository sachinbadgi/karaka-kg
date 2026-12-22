"""Standalone tests for vendored karaka_kg.svts_core engine (zero graph-harness runtime deps)."""

from __future__ import annotations

from pathlib import Path
import pytest

from karaka_kg.svts_core import (
    BindingModel,
    CycleDetectedError,
    DomainSpec,
    TopologyPattern,
    build_dual_kg,
    build_kg,
    compute_coverage,
    diagnose_failure,
    lint_spec_directory,
    minimize_dual_tests,
    sample_topologies,
    verify_dominator_guards,
    write_spec_yaml,
)


def test_svts_core_graph_dag_dominator_and_mincut() -> None:
    g = build_kg(
        [{"id": "gate"}, {"id": "w1"}, {"id": "w2"}, {"id": "witness"}],
        [
            {"source": "gate", "target": "w1"},
            {"source": "gate", "target": "w2"},
            {"source": "w1", "target": "witness"},
            {"source": "w2", "target": "witness"},
        ],
    )
    assert verify_dominator_guards(g, "gate", ["gate"], ["w1", "w2", "witness"])["is_guarded"] is True
    cut = diagnose_failure(g, "witness", "gate")
    assert cut["cut_value"] == 2
    with pytest.raises(CycleDetectedError):
        build_kg([{"id": "a"}, {"id": "b"}], [{"source": "a", "target": "b"}, {"source": "b", "target": "a"}])


def test_svts_core_dual_graph_solver_and_lint(tmp_path: Path) -> None:
    spec = DomainSpec(
        domain="CoreSmoke",
        nodes=[
            {"id": "R_Auth", "type": "Rule", "field": "amount", "op": ">=", "on_fail": 422},
            {"id": "Ep_Create_OPEN_Blocked", "type": "Rule", "expect_status": 409, "state_precondition": "OPEN", "action_target": "Ep_Create"},
            {"id": "Role_Anon", "type": "Role", "role": "ANONYMOUS"},
            {"id": "Ep_Create", "type": "Endpoint", "endpoint": "/items", "method": "post", "allowed_roles": ["ADMIN"]},
        ],
        edges=[{"source": "Role_Anon", "target": "Ep_Create", "relation": "BLOCKED_BY"}],
        bindings=[BindingModel(what_id="R_Auth", how_targets=["Ep_Create"], channel="api")],
        lifecycle={"states": ["NEW", "OPEN"], "transitions": {"Ep_Create": {"from": "NEW", "to": "OPEN"}}},
    )
    g_what, g_how = build_dual_kg(spec)
    assert "R_Auth" in g_what and "Ep_Create" in g_how
    skels = sample_topologies(g_how)
    assert any(s.topology == TopologyPattern.PI for s in skels)
    selected = minimize_dual_tests(g_how, spec.bindings, skels, g_what=g_what)
    assert compute_coverage(g_how, selected)["count"] >= 1
    write_spec_yaml(spec, tmp_path / "domain.yaml")
    errors = lint_spec_directory(str(tmp_path), strict_completeness=False)
    assert errors == []
