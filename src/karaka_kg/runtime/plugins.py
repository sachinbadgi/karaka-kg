"""Starter Karaṇa tool plugins (read_file, search_files, run_pytest, graph_harness) implementing KaranaToolContract."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from karaka_kg.runtime.tools import KaranaToolContract
from karaka_kg.svts.bridge_runner import run_vision_to_specs
from karaka_kg.svts_core.spec_lint import lint_spec_directory

_SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules", ".pytest_cache"}


@dataclass(frozen=True)
class KaranaPlugin:
    """Bundled self-contained tool plugin pairing its declarative contract with its callable."""

    contract: KaranaToolContract
    fn: Callable[[Dict[str, Any]], Any]


def _safe_path(root: Path, rel: str) -> Path:
    base = root.resolve()
    target = (base / rel).resolve()
    target.relative_to(base)  # raises ValueError on traversal outside root
    return target


def make_read_file_plugin(root_dir: str | Path, max_chars: int = 8000) -> KaranaPlugin:
    """READ plugin sandboxed strictly inside root_dir."""
    root = Path(root_dir)

    def _read(args: Dict[str, Any]) -> Dict[str, Any]:
        target = _safe_path(root, str(args["path"]))
        text = target.read_text(encoding="utf-8")
        return {"path": str(args["path"]), "content": text[:max_chars], "truncated": len(text) > max_chars}

    return KaranaPlugin(KaranaToolContract(tool_name="read_file", risk="READ"), _read)


def make_search_files_plugin(root_dir: str | Path, max_hits: int = 25) -> KaranaPlugin:
    """READ plugin performing bounded substring search strictly inside root_dir."""
    root = Path(root_dir).resolve()

    def _search(args: Dict[str, Any]) -> Dict[str, Any]:
        needle = str(args["query"]).lower()
        hits: List[Dict[str, Any]] = []
        for path in sorted(root.rglob("*")):
            if any(part in _SKIP_DIRS for part in path.parts):
                continue
            try:
                if not path.is_file():
                    continue
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for idx, line in enumerate(text.splitlines(), 1):
                if needle in line.lower():
                    hits.append({"path": str(path.relative_to(root)), "line": idx, "text": line.strip()[:160]})
                    if len(hits) >= max_hits:
                        return {"query": args["query"], "hits": hits, "truncated": True}
        return {"query": args["query"], "hits": hits, "truncated": False}

    return KaranaPlugin(KaranaToolContract(tool_name="search_files", risk="READ"), _search)


def make_run_pytest_plugin(root_dir: str | Path, timeout_s: int = 60) -> KaranaPlugin:
    """DRAFT plugin running pytest via explicit argv (never shell=True)."""
    root = Path(root_dir).resolve()

    def _pytest(args: Dict[str, Any]) -> Dict[str, Any]:
        targets = [str(t) for t in args.get("targets", ())]
        for t in targets:
            _safe_path(root, t)
        cmd = [sys.executable, "-m", "pytest", "-q", *targets]
        proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=timeout_s, check=False)
        return {"returncode": proc.returncode, "passed": proc.returncode == 0, "stdout": proc.stdout[-2000:], "stderr": proc.stderr[-1000:]}

    return KaranaPlugin(KaranaToolContract(tool_name="run_pytest", risk="DRAFT"), _pytest)


def make_graph_harness_plugin(external_cmd: Optional[Sequence[str]] = None, timeout_s: int = 120) -> KaranaPlugin:
    """IRREVERSIBLE intent-gated builder plugin: emits verified SVTS specs and optionally runs external graph-harness CLI."""

    def _build(args: Dict[str, Any]) -> Dict[str, Any]:
        out_dir = Path(str(args["out_dir"]))
        if external_cmd is not None:
            proc = subprocess.run([*external_cmd, str(out_dir)], capture_output=True, text=True, timeout=timeout_s, check=False)
            return {"mode": "external_harness", "returncode": proc.returncode, "passed": proc.returncode == 0, "stdout": proc.stdout[-2000:], "stderr": proc.stderr[-1000:]}
        brief = args["brief"]
        run_vision_to_specs(brief, out_dir)
        errors = lint_spec_directory(str(out_dir), strict_completeness=True)
        return {"mode": "svts_core_specs", "out_dir": str(out_dir), "files": sorted(p.name for p in out_dir.iterdir()), "lint_errors": errors, "passed": not errors}

    return KaranaPlugin(KaranaToolContract(tool_name="invoke_graph_harness", risk="IRREVERSIBLE", require_intent=True), _build)


def build_default_plugins(root_dir: str | Path, external_harness_cmd: Optional[Sequence[str]] = None) -> Dict[str, KaranaPlugin]:
    """Convenience builder returning the 4 starter Karaṇa plugins keyed by tool_name."""
    items = (
        make_read_file_plugin(root_dir),
        make_search_files_plugin(root_dir),
        make_run_pytest_plugin(root_dir),
        make_graph_harness_plugin(external_cmd=external_harness_cmd),
    )
    return {p.contract.tool_name: p for p in items}
