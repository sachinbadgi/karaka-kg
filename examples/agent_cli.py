"""CLI entrypoint driving karaka_kg.runtime.AgentRunner with optional local Ollama planner.

Usage:
    PYTHONPATH=src python3 examples/agent_cli.py --workspace . --goal "Find ContextPocket" --state-dir /tmp/agent_state
    PYTHONPATH=src python3 examples/agent_cli.py --workspace . --goal "Find ContextPocket" --use-ollama --state-dir /tmp/agent_state
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

from karaka_kg.commitment import StateLedger
from karaka_kg.runtime import AgentRunner, StepProposal, build_default_plugins
from karaka_kg.store.graph_store import InMemoryGraphStore

OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
OLLAMA_MODEL = "muse-glimmer-1.5:latest"


def _compact_history(history: List[Dict[str, Any]]) -> str:
    compact = []
    for item in history[-5:]:
        out = item.get("output")
        summary = (
            {k: out[k] for k in ("path", "passed", "files", "lint_errors", "returncode") if k in out}
            if isinstance(out, dict) else out
        )
        compact.append({"step": item.get("step"), "tool": item.get("tool"), "status": item.get("status"), "output": summary})
    return json.dumps(compact, default=str)[:2000]


def _ollama_planner(goal: str, history: List[Dict[str, Any]], step: int) -> StepProposal:
    prompt = (
        "You are a governed local agent planner. Return ONLY JSON with keys:\n"
        '  {"done": bool, "tool": "read_file"|"search_files"|"run_pytest"|"invoke_graph_harness", "args": {...}, "intent": "...", "summary": "..."}\n'
        f"Goal: {goal}\nStep: {step}\nHistory: {_compact_history(history)}\n"
    )
    body = json.dumps({"model": OLLAMA_MODEL, "prompt": prompt, "stream": False, "format": "json"}).encode("utf-8")
    req = urllib.request.Request(OLLAMA_URL, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.loads(json.loads(resp.read().decode("utf-8")).get("response", "{}"))
    return StepProposal(
        tool=str(data.get("tool", "")),
        args=dict(data.get("args") or {}),
        intent=str(data.get("intent", "")),
        done=bool(data.get("done", False)),
        summary=str(data.get("summary", "")),
    )


def _demo_planner(goal: str, history: List[Dict[str, Any]], step: int) -> StepProposal:
    if step == 0:
        return StepProposal(tool="search_files", args={"query": goal.split()[-1]}, intent=goal)
    return StepProposal(done=True, summary=f"Explored workspace for '{goal}' in {len(history)} step(s).")


def _interactive_approver(tool: str, args: Dict[str, Any], intent: str) -> bool:
    if not sys.stdin.isatty():
        return False
    ans = input(f"[Rāja-Nivedana] Approve IRREVERSIBLE tool '{tool}' intent='{intent}' args={args}? [y/N]: ")
    return ans.strip().lower() == "y"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the governed local karaka-kg AgentRunner.")
    parser.add_argument("--workspace", default=".", help="Sandboxed workspace directory for read/search/pytest plugins")
    parser.add_argument("--goal", required=True, help="Goal or vision statement")
    parser.add_argument("--state-dir", default="", help="Optional directory to persist kg.db and ledger.db")
    parser.add_argument("--use-ollama", action="store_true", help="Use local Ollama planner instead of deterministic demo planner")
    parser.add_argument("--auto-approve", action="store_true", help="Auto-approve IRREVERSIBLE tools (testing only)")
    parser.add_argument("--max-steps", type=int, default=6)
    args = parser.parse_args()

    state_dir = Path(args.state_dir) if args.state_dir else None
    store = InMemoryGraphStore.load_sqlite(state_dir / "kg.db") if (state_dir and (state_dir / "kg.db").exists()) else InMemoryGraphStore()
    ledger = StateLedger.load_sqlite(state_dir / "ledger.db") if (state_dir and (state_dir / "ledger.db").exists()) else StateLedger()

    runner = AgentRunner(
        plugins=build_default_plugins(args.workspace),
        planner=_ollama_planner if args.use_ollama else _demo_planner,
        store=store,
        ledger=ledger,
        approver=(lambda *_: True) if args.auto_approve else _interactive_approver,
        state_dir=state_dir,
        max_steps=args.max_steps,
    )
    report = runner.run(args.goal)
    print(json.dumps(report.__dict__, indent=2, default=str))


if __name__ == "__main__":
    main()
