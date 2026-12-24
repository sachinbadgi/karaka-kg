"""End-to-end tests for Antigravity lifecycle hooks, pure-stdlib MCP server, and duplicate-call guard."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict

from karaka_kg.commitment import StateLedger
from karaka_kg.runtime import AgentRunner, StepProposal, build_default_plugins

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK_SCRIPT = REPO_ROOT / "integrations" / "antigravity" / "karaka_hook.py"
MCP_SCRIPT = REPO_ROOT / "integrations" / "antigravity" / "karaka_mcp_server.py"


def _run_hook(payload: Dict[str, Any], state_dir: Path) -> Dict[str, Any]:
    env = {**os.environ, "KARAKA_STATE_DIR": str(state_dir)}
    proc = subprocess.run([sys.executable, str(HOOK_SCRIPT)], input=json.dumps(payload), capture_output=True, text=True, env=env, check=True)
    return json.loads(proc.stdout)


def test_antigravity_hook_lifecycle_and_ledger(tmp_path: Path) -> None:
    sdir = tmp_path / "state"
    start = _run_hook({"hookEventName": "SessionStart"}, sdir)
    assert "karaka-kg governor active" in start["injectSteps"][0]["systemMessage"]["systemMessage"]

    deny = _run_hook({"hookEventName": "PreToolUse", "toolCall": {"name": "run_command", "args": {"CommandLine": "rm -rf /"}}}, sdir)
    assert deny["decision"] == "deny" and "MAHAVRATA_VETO" in deny["reason"]

    ask = _run_hook({"hookEventName": "PreToolUse", "toolCall": {"name": "edit_file", "args": {"Path": "/x/graph-harness/a.py"}}}, sdir)
    assert ask["decision"] == "force_ask" and "RAJA_NIVEDANA_REQUIRED" in ask["reason"]

    allow = _run_hook({"hookEventName": "PreToolUse", "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest -q"}}}, sdir)
    assert allow["decision"] == "allow"

    post = _run_hook({"hookEventName": "PostToolUse", "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest -q"}}}, sdir)
    assert post == {}
    ledger = StateLedger.load_sqlite(sdir / "ledger.db")
    assert len(ledger.blocks) == 1 and ledger.verify_chain_integrity()


def test_karaka_mcp_server_jsonrpc_stdio(tmp_path: Path) -> None:
    spec_dir = tmp_path / "mcp_specs"
    sdir = tmp_path / "mcp_state"
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "karaka_check_dharma_gate", "arguments": {"base_scope": "SADHARANA", "base_polarity": "INHIBITORY", "override_scope": "APADDHARMA", "has_emergency_proof": True}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "karaka_reconcile_samanvaya", "arguments": {"claims": [{"pocket_key": "a", "polarity": "POSITIVE"}, {"pocket_key": "b", "polarity": "INHIBITORY"}]}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "karaka_emit_svts_specs", "arguments": {"out_dir": str(spec_dir), "brief": {"domain": "MCPDemo", "kala": "2026", "entities": [{"id": "Act", "label": "PredicateNode", "allowed_roles": ["USER"]}, {"id": "Obj", "label": "NominalNode"}], "relations": [{"src": "Act", "dst": "Obj", "role": "KARMA", "adhikara": "USER", "witness_count": 2}], "lifecycle": {"states": ["OPEN", "DONE"], "transitions": {"Ep_Do": {"from": "OPEN", "to": "DONE"}}}}}}},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "karaka_verify_witness", "arguments": {"spec_dir": str(spec_dir)}}},
        {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "karaka_ledger_status", "arguments": {}}},
    ]
    env = {**os.environ, "KARAKA_STATE_DIR": str(sdir)}
    proc = subprocess.run([sys.executable, str(MCP_SCRIPT)], input="\n".join(json.dumps(r) for r in requests) + "\n", capture_output=True, text=True, env=env, check=True)
    res = {json.loads(ln)["id"]: json.loads(ln)["result"] for ln in proc.stdout.splitlines() if ln.strip()}
    assert res[1]["serverInfo"]["name"] == "karaka-kg-mcp"
    assert len(res[2]["tools"]) == 5
    assert json.loads(res[3]["content"][0]["text"])["allowed"] is False
    assert json.loads(res[4]["content"][0]["text"])["status"] == "HARMONIZED"
    assert json.loads(res[5]["content"][0]["text"])["passed"] is True
    assert json.loads(res[6]["content"][0]["text"])["accepted"] is True
    assert json.loads(res[7]["content"][0]["text"])["chain_valid"] is True


def test_karaka_mcp_fail_closed_validation_and_external_plugin(tmp_path: Path) -> None:
    ext_spec = tmp_path / "ext_specs"
    ext_spec.mkdir()
    (ext_spec / "what.yaml").write_text(
        'domain: "ExtDemo"\nplugins: ["symphony_svts.nonexistent_plugin:register"]\nnodes:\n  - {id: Req_A, type: Requirement}\n'
        'edges: []\nbindings:\n  - {what_id: Req_A, how_targets: [How_A], channel: api}\n',
        encoding="utf-8",
    )
    (ext_spec / "how.yaml").write_text(
        'domain: "ExtDemoHow"\nlifecycle:\n  states: [OPEN, DONE]\n  transitions:\n    How_A: {from: OPEN, to: DONE}\n'
        'nodes:\n  - {id: How_A, type: ApiEndpointState, endpoint: /a, method: GET}\n'
        'edges:\n  - {source: How_A, target: How_A, relation: BLOCKED_BY, invariant: {state_precondition: DONE, expect_status: 409}}\n',
        encoding="utf-8",
    )
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "karaka_check_dharma_gate", "arguments": {"base_scope": "SVADHARMA", "base_polarity": "POSITIVE", "override_scope": "SVADHARMA", "mahavrata_violated": True}}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "karaka_check_dharma_gate", "arguments": {"base_scope": "bad", "base_polarity": "deny", "override_scope": "bad"}}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "karaka_reconcile_samanvaya", "arguments": {"claims": [{"scope": "x", "polarity": "affirm"}]}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "karaka_reconcile_samanvaya", "arguments": {"claims": [{"pocket_key": "p1", "polarity": "POSITIVE"}, {"pocket_key": "p1", "polarity": "INHIBITORY"}]}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "karaka_verify_witness", "arguments": {"spec_dir": str(ext_spec)}}},
    ]
    env = {**os.environ, "KARAKA_STATE_DIR": str(tmp_path / "st")}
    proc = subprocess.run([sys.executable, str(MCP_SCRIPT)], input="\n".join(json.dumps(r) for r in requests) + "\n", capture_output=True, text=True, env=env, check=True)
    res = {json.loads(ln)["id"]: json.loads(ln)["result"] for ln in proc.stdout.splitlines() if ln.strip()}
    assert json.loads(res[1]["content"][0]["text"])["allowed"] is False
    assert res[2].get("isError") is True
    assert res[3].get("isError") is True
    assert json.loads(res[4]["content"][0]["text"])["status"] == "BADHA_REQUIRED"
    assert json.loads(res[5]["content"][0]["text"])["accepted"] is True


def test_llm_mapper_cloud_gemini_and_fallback_transport(monkeypatch) -> None:
    import io
    import urllib.request
    from karaka_kg.mapper import llm_mapper

    monkeypatch.delenv("KARAKA_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert llm_mapper.resolve_default_transport() is llm_mapper._default_ollama_transport

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    assert llm_mapper.resolve_default_transport() is llm_mapper._gemini_transport
    assert llm_mapper.resolve_default_transport("ollama") is llm_mapper._default_ollama_transport

    captured: Dict[str, Any] = {}

    class _FakeResp(io.BytesIO):
        def __enter__(self) -> "_FakeResp":
            return self
        def __exit__(self, *_: Any) -> None:
            return None

    def _fake_urlopen(req: Any, timeout: int = 30) -> _FakeResp:
        captured["url"] = req.full_url
        captured["timeout"] = timeout
        body = {"candidates": [{"content": {"parts": [{"text": json.dumps({"predicate": "p", "nominals": [], "candidate_edges": []})}]}}]}
        return _FakeResp(json.dumps(body).encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    out = llm_mapper.LLMMapper(provider="gemini").map_clause({"text": "sun in h1"}, [])
    assert out["predicate"] == "p"
    assert "generativelanguage.googleapis.com" in captured["url"]
    assert captured["timeout"] == 30


def test_runner_blocks_duplicate_irreversible_call(tmp_path: Path) -> None:
    spec_dir = tmp_path / "dup_specs"
    brief: Dict[str, Any] = {
        "domain": "DupGuard", "kala": "2026",
        "entities": [{"id": "Act", "label": "PredicateNode", "allowed_roles": ["U"]}, {"id": "Obj", "label": "NominalNode"}],
        "relations": [{"src": "Act", "dst": "Obj", "role": "KARMA", "adhikara": "U", "witness_count": 2}],
        "lifecycle": {"states": ["OPEN", "DONE"], "transitions": {"Ep_Do": {"from": "OPEN", "to": "DONE"}}},
    }
    def loop_planner(goal: str, hist: list[Dict[str, Any]], step: int) -> StepProposal:
        return StepProposal(tool="invoke_graph_harness", args={"brief": brief, "out_dir": str(spec_dir)}, intent="emit_once")

    rep = AgentRunner(plugins=build_default_plugins(tmp_path), planner=loop_planner, approver=lambda *_: True, max_steps=5).run("Emit once")
    assert rep.status == "ESCALATED"
    assert rep.escalations[0]["kind"] == "DUPLICATE_CALL_GUARD"
    assert rep.ledger_blocks == 1
