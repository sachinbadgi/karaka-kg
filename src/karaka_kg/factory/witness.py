"""L2b: Parīkṣaka independent raw-artifact audit (AS 2.9.32-33; distinct from Sāṅkhya/Vedānta Sākṣī consciousness)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from karaka_kg.factory.charter import path_in_scope
from karaka_kg.svts_core.spec_lint import lint_spec_directory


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
    allow_no_spec: bool = False,
) -> WitnessVerdict:
    """Fail-closed raw-disk audit via svts_core strict lint + scope check; ignores worker_claim prose."""
    _ = worker_claim
    if spec_dir is None and not allow_no_spec:
        return WitnessVerdict(False, ["Missing spec_dir: Witness fails closed (AS 2.9.32-33)."], int(regressions), "Rejected (missing spec_dir)")
    if spec_dir is not None and not Path(spec_dir).is_dir():
        return WitnessVerdict(False, [f"Missing or invalid spec_dir: {spec_dir}"], int(regressions), "Rejected (invalid spec_dir)")
    lint_errors = lint_spec_directory(str(spec_dir), strict_completeness=True) if spec_dir is not None else []
    if owned_paths:
        lint_errors.extend(f"Out-of-scope mutation: {p}" for p in changed_paths if not path_in_scope(p, owned_paths))
    ok = not lint_errors and int(regressions) == 0
    return WitnessVerdict(ok, lint_errors, int(regressions), "OK" if ok else f"Rejected (lint_errors={len(lint_errors)}, regressions={regressions})")
