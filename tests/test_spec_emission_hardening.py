"""TDD tests verifying fail-closed spec emission and witness hardening (no empty what/how/when specs)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict

import pytest

from karaka_kg.factory.witness import verify_raw_artifacts
from karaka_kg.svts.bridge_runner import run_vision_to_specs
from karaka_kg.svts_core.spec_lint import lint_spec_directory

REPO_ROOT = Path(__file__).resolve().parent.parent
MCP_SCRIPT = REPO_ROOT / "integrations" / "antigravity" / "karaka_mcp_server.py"


def test_run_vision_to_specs_rejects_empty_brief_without_writing(tmp_path: Path) -> None:
    out_dir = tmp_path / "empty_brief"
    with pytest.raises(ValueError, match="entity"):
        run_vision_to_specs({"domain": "EmptyDemo", "entities": [], "relations": []}, out_dir)
    assert not out_dir.exists()


def test_run_vision_to_specs_rejects_nominal_only_brief_without_writing(tmp_path: Path) -> None:
    out_dir = tmp_path / "nominal_only"
    brief: Dict[str, Any] = {
        "domain": "NominalOnly",
        "kala": "2026",
        "entities": [{"id": "Sun", "label": "NominalNode"}, {"id": "H1", "label": "NominalNode"}],
        "relations": [{"src": "Sun", "dst": "H1", "rel_type": "HAS_KARAKA"}],
    }
    with pytest.raises(ValueError, match="endpoint"):
        run_vision_to_specs(brief, out_dir)
    assert not out_dir.exists()


def test_run_vision_to_specs_rejects_empty_kala_when_without_writing(tmp_path: Path) -> None:
    out_dir = tmp_path / "empty_kala"
    brief: Dict[str, Any] = {
        "domain": "NoKala",
        "kala": "",
        "entities": [{"id": "Act", "label": "PredicateNode"}],
        "relations": [],
    }
    with pytest.raises(ValueError, match="when"):
        run_vision_to_specs(brief, out_dir)
    assert not out_dir.exists()


def test_strict_lint_rejects_empty_dir_and_empty_layer_specs(tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty_dir"
    empty_dir.mkdir()
    errs = lint_spec_directory(str(empty_dir), strict_completeness=True)
    assert any("Empty spec directory" in e for e in errs)

    hollow = tmp_path / "hollow"
    hollow.mkdir()
    (hollow / "what.yaml").write_text("domain: HollowWhat\nnodes: []\nedges: []\nbindings: []\n", encoding="utf-8")
    (hollow / "how.yaml").write_text(
        "domain: HollowHow\nlifecycle:\n  states: [OPEN]\n  transitions: {}\nnodes: []\nedges: []\n",
        encoding="utf-8",
    )
    (hollow / "when.yaml").write_text("domain: HollowWhen\nepochs: []\nnodes: []\nedges: []\n", encoding="utf-8")
    hollow_errs = lint_spec_directory(str(hollow), strict_completeness=True)
    assert any("Empty what spec" in e for e in hollow_errs)
    assert any("Empty how spec" in e for e in hollow_errs)
    assert any("Empty when spec" in e for e in hollow_errs)


def test_strict_lint_rejects_what_without_bindings(tmp_path: Path) -> None:
    d = tmp_path / "no_bindings"
    d.mkdir()
    (d / "what.yaml").write_text(
        "domain: NoBind\nnodes:\n  - {id: Req_A, type: Requirement}\nedges: []\nbindings: []\n",
        encoding="utf-8",
    )
    (d / "how.yaml").write_text(
        "domain: NoBindHow\nlifecycle:\n  states: [OPEN]\n  transitions: {}\n"
        "nodes:\n  - {id: Ep_A, type: ApiEndpointState, endpoint: /a, method: get}\nedges: []\n",
        encoding="utf-8",
    )
    errs = lint_spec_directory(str(d), strict_completeness=True)
    assert any("Empty what spec" in e for e in errs)


def test_witness_fails_closed_on_missing_dir_and_empty_when(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist"
    v_missing = verify_raw_artifacts(spec_dir=missing, regressions=0)
    assert v_missing.accepted is False
    assert any("Missing or invalid spec_dir" in e for e in v_missing.lint_errors)

    empty_when = tmp_path / "empty_when"
    empty_when.mkdir()
    (empty_when / "what.yaml").write_text(
        "domain: ValidWhat\nnodes:\n  - {id: Req_A, type: Requirement}\nedges: []\n"
        "bindings:\n  - {what_id: Req_A, how_targets: [Ep_A], channel: api}\n",
        encoding="utf-8",
    )
    (empty_when / "how.yaml").write_text(
        "domain: ValidHow\nlifecycle:\n  states: [OPEN]\n  transitions: {}\n"
        "nodes:\n  - {id: Ep_A, type: ApiEndpointState, endpoint: /a, method: get}\nedges: []\n",
        encoding="utf-8",
    )
    (empty_when / "when.yaml").write_text("domain: EmptyWhen\nepochs: []\nnodes: []\nedges: []\n", encoding="utf-8")
    v_empty_when = verify_raw_artifacts(spec_dir=empty_when, regressions=0)
    assert v_empty_when.accepted is False
    assert any("Empty when spec" in e for e in v_empty_when.lint_errors)


def test_mcp_emit_svts_specs_fails_closed_on_empty_or_invalid_inputs(tmp_path: Path) -> None:
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "karaka_emit_svts_specs", "arguments": {"out_dir": str(tmp_path / "bad1"), "brief": {"domain": "Empty", "entities": []}}}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "karaka_emit_svts_specs", "arguments": {"out_dir": "   ", "brief": {"domain": "X", "entities": [{"id": "A", "label": "PredicateNode"}]}}}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "karaka_emit_svts_specs", "arguments": {"out_dir": str(tmp_path / "bad3"), "brief": "not-a-dict"}}},
    ]
    env = {**os.environ, "KARAKA_STATE_DIR": str(tmp_path / "st")}
    proc = subprocess.run([sys.executable, str(MCP_SCRIPT)], input="\n".join(json.dumps(r) for r in requests) + "\n", capture_output=True, text=True, env=env, check=True)
    res = {json.loads(ln)["id"]: json.loads(ln)["result"] for ln in proc.stdout.splitlines() if ln.strip()}
    assert res[1].get("isError") is True
    assert res[2].get("isError") is True
    assert res[3].get("isError") is True
    assert not (tmp_path / "bad1").exists()
    assert not (tmp_path / "bad3").exists()
