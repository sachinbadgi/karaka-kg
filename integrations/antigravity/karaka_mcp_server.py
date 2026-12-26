"""Zero-dependency pure-stdlib JSON-RPC 2.0 Stdio MCP server exposing karaka-kg to Antigravity."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from karaka_kg.commitment.ledger import StateLedger  # noqa: E402
from karaka_kg.factory.witness import verify_raw_artifacts  # noqa: E402
from karaka_kg.svts.bridge_runner import run_vision_to_specs  # noqa: E402
from karaka_kg.svts_core.spec_lint import lint_spec_directory  # noqa: E402
from karaka_kg.validator.dharma_gate import check_mahavrata_override, evaluate_danda  # noqa: E402
from karaka_kg.validator.nyaya_logic import reconcile_samanvaya  # noqa: E402

PROTOCOL_VERSION = "2024-11-05"

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "karaka_check_dharma_gate",
        "description": "Evaluate YS 2.31 Mahāvrata non-override and MS 8.129/AS 1.4 graduated Daṇḍa (fail-closed on invalid enums or mahavrata_violated=True).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_scope": {"type": "string", "enum": ["SADHARANA", "SVADHARMA"]},
                "base_polarity": {"type": "string", "enum": ["POSITIVE", "INHIBITORY"]},
                "override_scope": {"type": "string", "enum": ["SADHARANA", "SVADHARMA", "APADDHARMA", "DESHA", "KALA", "PATRA"]},
                "has_emergency_proof": {"type": "boolean"},
                "mahavrata_violated": {"type": "boolean"},
                "intentional": {"type": "boolean"},
            },
            "required": ["base_scope", "base_polarity", "override_scope"],
        },
    },
    {
        "name": "karaka_reconcile_samanvaya",
        "description": "Brahma Sūtra 1.1.4 Samanvaya: harmonize claims by pocket_key scope before invoking Bādha (fail-closed on malformed claims).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "claims": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "pocket_key": {"type": "string"},
                            "polarity": {"type": "string", "enum": ["POSITIVE", "INHIBITORY"]},
                        },
                        "required": ["pocket_key", "polarity"],
                    },
                }
            },
            "required": ["claims"],
        },
    },
    {
        "name": "karaka_emit_svts_specs",
        "description": "Emit verified what.yaml/how.yaml/when.yaml specs from a brief and run strict svts_core lint.",
        "inputSchema": {
            "type": "object",
            "properties": {"brief": {"type": "object"}, "out_dir": {"type": "string"}},
            "required": ["brief", "out_dir"],
        },
    },
    {
        "name": "karaka_verify_witness",
        "description": "Run Parīkṣaka fail-closed raw-disk audit on a spec directory (ignores worker prose).",
        "inputSchema": {
            "type": "object",
            "properties": {"spec_dir": {"type": "string"}, "regressions": {"type": "integer"}},
            "required": ["spec_dir"],
        },
    },
    {
        "name": "karaka_ledger_status",
        "description": "Load SQLite StateLedger and verify SHA-256 chain integrity.",
        "inputSchema": {"type": "object", "properties": {"ledger_path": {"type": "string"}}},
    },
]


def _default_ledger_path() -> Path:
    custom = os.environ.get("KARAKA_STATE_DIR")
    return (Path(custom) if custom else REPO_ROOT / ".agents" / ".karaka_state") / "ledger.db"


_VALID_BASE_SCOPES = {"SADHARANA", "SVADHARMA"}
_VALID_POLARITIES = {"POSITIVE", "INHIBITORY"}
_VALID_OVERRIDE_SCOPES = {"SADHARANA", "SVADHARMA", "APADDHARMA", "DESHA", "KALA", "PATRA"}


def _dispatch_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "karaka_check_dharma_gate":
        base_scope = str(args["base_scope"]).strip().upper()
        base_polarity = str(args["base_polarity"]).strip().upper()
        override_scope = str(args["override_scope"]).strip().upper()
        if base_scope not in _VALID_BASE_SCOPES:
            raise ValueError(f"Invalid base_scope '{args['base_scope']}'; expected one of {sorted(_VALID_BASE_SCOPES)}")
        if base_polarity not in _VALID_POLARITIES:
            raise ValueError(f"Invalid base_polarity '{args['base_polarity']}'; expected one of {sorted(_VALID_POLARITIES)}")
        if override_scope not in _VALID_OVERRIDE_SCOPES:
            raise ValueError(f"Invalid override_scope '{args['override_scope']}'; expected one of {sorted(_VALID_OVERRIDE_SCOPES)}")
        allowed, reason = check_mahavrata_override(
            base_scope,
            base_polarity,
            override_scope,
            bool(args.get("has_emergency_proof", False)),
        )
        explicit_violation = bool(args.get("mahavrata_violated", False))
        if explicit_violation and allowed:
            allowed = False
            reason = "MAHAVRATA_VIOLATION: explicit mahavrata_violated=True fails closed (YS 2.31)."
        verdict = evaluate_danda(
            mahavrata_violated=explicit_violation or not allowed,
            intentional=bool(args.get("intentional", False)),
        )
        return {"allowed": allowed, "reason": reason, "danda": verdict.__dict__}
    if name == "karaka_reconcile_samanvaya":
        claims = args["claims"]
        if not isinstance(claims, list) or not claims:
            raise ValueError("claims must be a non-empty list of {'pocket_key', 'polarity'} objects.")
        normalized: List[Dict[str, Any]] = []
        for idx, c in enumerate(claims):
            if not isinstance(c, dict):
                raise ValueError(f"claims[{idx}] must be an object.")
            pk = str(c.get("pocket_key") or "").strip()
            pol = str(c.get("polarity") or "").strip().upper()
            if not pk:
                raise ValueError(f"claims[{idx}] missing required non-empty 'pocket_key'.")
            if pol not in _VALID_POLARITIES:
                raise ValueError(f"claims[{idx}] has invalid polarity '{c.get('polarity')}'; expected one of {sorted(_VALID_POLARITIES)}.")
            normalized.append({**c, "pocket_key": pk, "polarity": pol})
        return reconcile_samanvaya(normalized)
    if name == "karaka_emit_svts_specs":
        raw_out = str(args.get("out_dir") or "").strip()
        if not raw_out:
            raise ValueError("out_dir must be a non-empty directory path.")
        if not isinstance(args.get("brief"), dict):
            raise ValueError("brief must be a JSON object.")
        out_dir = Path(raw_out)
        run_vision_to_specs(args["brief"], out_dir)
        errors = lint_spec_directory(str(out_dir), strict_completeness=True)
        return {"out_dir": str(out_dir), "files": sorted(p.name for p in out_dir.iterdir()), "lint_errors": errors, "passed": not errors}
    if name == "karaka_verify_witness":
        verdict = verify_raw_artifacts(spec_dir=str(args["spec_dir"]), regressions=int(args.get("regressions", 0)))
        return verdict.__dict__
    if name == "karaka_ledger_status":
        db = Path(str(args["ledger_path"])) if args.get("ledger_path") else _default_ledger_path()
        if not db.exists():
            return {"exists": False, "path": str(db), "blocks": 0, "chain_valid": True}
        ledger = StateLedger.load_sqlite(db)
        return {"exists": True, "path": str(db), "blocks": len(ledger.blocks), "chain_valid": ledger.verify_chain_integrity()}
    raise ValueError(f"Unknown tool: {name}")


def handle_rpc(req: Dict[str, Any]) -> Dict[str, Any] | None:
    method = req.get("method")
    rid = req.get("id")
    params = req.get("params") or {}
    if method == "notifications/initialized" or rid is None:
        return None
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {}}, "serverInfo": {"name": "karaka-kg-mcp", "version": "0.1.0"}}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        try:
            res = _dispatch_tool(str(params.get("name", "")), dict(params.get("arguments") or {}))
            return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": json.dumps(res, indent=2)}]}}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": rid, "result": {"isError": True, "content": [{"type": "text", "text": str(exc)}]}}
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req = json.loads(line)
        resp = handle_rpc(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
