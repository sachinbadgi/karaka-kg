"""L2b: Parīkṣaka independent raw-artifact audit (AS 2.9.32-33; distinct from Sāṅkhya/Vedānta Sākṣī consciousness)."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from karaka_kg.factory.charter import path_in_scope
from karaka_kg.svts_core.spec_lint import lint_spec_directory

_LOG_ATTRS = frozenset({"debug", "info", "warning", "warn", "error", "exception", "critical", "log"})


def _audit_code_hygiene(code_paths: Tuple[str, ...]) -> List[str]:
    errs: List[str] = []
    for raw in code_paths:
        p = Path(raw)
        if not p.is_file():
            errs.append(f"Missing code_path: {raw}")
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
        has_logger = any(
            (isinstance(n, ast.Name) and n.id == "logger" and isinstance(n.ctx, ast.Store))
            or (isinstance(n, (ast.Import, ast.ImportFrom)) and any((a.asname or a.name.split(".")[0]) == "logger" for a in n.names))
            for n in ast.walk(tree)
        )
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler) and (node.type is None or (isinstance(node.type, ast.Name) and node.type.id == "Exception")):
                safe = any(isinstance(s, ast.Raise) or (isinstance(s, ast.Call) and isinstance(s.func, ast.Attribute) and s.func.attr in _LOG_ATTRS) for s in ast.walk(ast.Module(body=node.body, type_ignores=[])))
                if not safe and any(isinstance(s, (ast.Pass, ast.Continue)) or (isinstance(s, (ast.Return, ast.Assign)) and isinstance(s.value, (ast.Dict, ast.List, ast.Constant))) for s in node.body):
                    errs.append(f"swallowed_exception: {p.name}:{node.lineno}")
            elif not has_logger and isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "logger" and node.func.attr in _LOG_ATTRS:
                errs.append(f"undefined_logger: {p.name}:{node.lineno}")
    return errs


@dataclass(frozen=True)
class WitnessVerdict:
    """Deterministic acceptance verdict produced solely from raw disk artifacts and scope checks."""

    accepted: bool
    lint_errors: List[str]
    regressions: int
    reason: str


def verify_raw_artifacts(
    spec_dir: Optional[str | Path] = None,
    regressions: int = 0,
    worker_claim: str = "",
    *,
    changed_paths: Tuple[str, ...] = (),
    owned_paths: Tuple[str, ...] = (),
    code_paths: Tuple[str, ...] = (),
    allow_no_spec: bool = False,
) -> WitnessVerdict:
    """Fail-closed raw-disk audit via svts_core strict lint, scope, and Python runtime hygiene; ignores worker_claim prose."""
    _ = worker_claim
    if spec_dir is None and not allow_no_spec:
        return WitnessVerdict(False, ["Missing spec_dir: Witness fails closed (AS 2.9.32-33)."], int(regressions), "Rejected (missing spec_dir)")
    if spec_dir is not None and not Path(spec_dir).is_dir():
        return WitnessVerdict(False, [f"Missing or invalid spec_dir: {spec_dir}"], int(regressions), "Rejected (invalid spec_dir)")
    lint_errors = lint_spec_directory(str(spec_dir), strict_completeness=True) if (spec_dir is not None and not allow_no_spec) else []
    if owned_paths:
        lint_errors.extend(f"Out-of-scope mutation: {p}" for p in changed_paths if not path_in_scope(p, owned_paths))
    if code_paths:
        lint_errors.extend(_audit_code_hygiene(code_paths))
    ok = not lint_errors and int(regressions) == 0
    return WitnessVerdict(ok, lint_errors, int(regressions), "OK" if ok else f"Rejected (lint_errors={len(lint_errors)}, regressions={regressions})")
