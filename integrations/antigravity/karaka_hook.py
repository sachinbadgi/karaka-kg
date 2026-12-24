"""Antigravity lifecycle hook bridging SessionStart / PreToolUse / PostToolUse to karaka-kg & SQLite StateLedger."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from karaka_kg.commitment.ledger import StateLedger  # noqa: E402

_MAHAVRATA_DENY_PATTERNS = (
    re.compile(r"\brm\s+-rf\s+/(\s|$)"),
    re.compile(r"\bgit\s+push\s+.*--force\b"),
    re.compile(r"\bcurl\b.*\|\s*(sh|bash)\b"),
)
_PROTECTED_MARKERS = ("graph-harness", "graph-deterministic-harness", ".env")


def _state_dir(payload: Dict[str, Any]) -> Path:
    custom = os.environ.get("KARAKA_STATE_DIR")
    if custom:
        return Path(custom)
    return REPO_ROOT / ".agents" / ".karaka_state"


def _hmac_keys() -> Dict[str, str]:
    return {
        "hook": os.environ.get("KARAKA_HOOK_KEY", "karaka_local_hook_key"),
        "tool": os.environ.get("KARAKA_TOOL_KEY", "karaka_local_tool_key"),
    }


def _load_ledger(state_dir: Path) -> StateLedger:
    db = state_dir / "ledger.db"
    return StateLedger.load_sqlite(db) if db.exists() else StateLedger()


def handle_event(payload: Dict[str, Any]) -> Dict[str, Any]:
    event = str(payload.get("hookEventName", ""))
    state_dir = _state_dir(payload)
    ledger_db = state_dir / "ledger.db"

    if event == "SessionStart":
        ledger = _load_ledger(state_dir)
        valid = ledger.verify_chain_integrity()
        msg = f"karaka-kg governor active: StateLedger blocks={len(ledger.blocks)}, chain_valid={valid}."
        return {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}

    if event == "PreToolUse":
        tc = payload.get("toolCall") or {}
        name = str(tc.get("name", ""))
        args = tc.get("args") or {}
        text = json.dumps(args, default=str)
        if name == "run_command":
            cmd = str(args.get("CommandLine", ""))
            for pat in _MAHAVRATA_DENY_PATTERNS:
                if pat.search(cmd):
                    return {"decision": "deny", "reason": f"MAHAVRATA_VETO: destructive command blocked ({pat.pattern})."}
        if name in ("edit_file", "write_file"):
            target = str(args.get("Path", ""))
            if any(m in target for m in _PROTECTED_MARKERS):
                return {"decision": "force_ask", "reason": f"RAJA_NIVEDANA_REQUIRED: protected path '{target}'."}
        if any(m in text for m in ("../graph-harness", "../graph-deterministic-harness")) and name == "run_command":
            return {"decision": "force_ask", "reason": "RAJA_NIVEDANA_REQUIRED: sibling protected repo referenced."}
        return {"decision": "allow"}

    if event == "PostToolUse":
        tc = payload.get("toolCall") or {}
        name = str(tc.get("name", "unknown"))
        args = tc.get("args") or {}
        err = payload.get("error")
        ledger = _load_ledger(state_dir)
        keys = _hmac_keys()
        digest = hashlib.sha256(json.dumps({"tool": name, "args": args, "error": err}, sort_keys=True, default=str).encode("utf-8")).hexdigest()
        ledger.append_entry(f"agy:{name}", "antigravity", name, digest, source_key=keys["hook"], target_key=keys["tool"])
        ledger.save_sqlite(ledger_db)
        return {}

    return {}


def main() -> None:
    raw = sys.stdin.read().strip()
    payload = json.loads(raw) if raw else {}
    out = handle_event(payload)
    sys.stdout.write(json.dumps(out))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
