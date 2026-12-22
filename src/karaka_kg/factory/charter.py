"""L1: Pañcāṅga wave charter (Arthaśāstra 1.15.42) and Anubandha-Catuṣṭaya plugin manifest."""

from __future__ import annotations

import posixpath
from dataclasses import dataclass, field
from typing import Any, List, Tuple


class CharterError(ValueError):
    """Raised when a wave charter, plugin manifest, or council plan violates governance rules."""


@dataclass(frozen=True)
class PanchangaCharter:
    """5-limb wave charter required before spawning any council workers."""

    wave_id: str
    arambhopaya: str
    purusa_dravya: List[str]
    desa_kala_vibhaga: str
    vinipata_pratikara: str
    karya_siddhi: str

    def __post_init__(self) -> None:
        text_fields = (self.wave_id, self.arambhopaya, self.desa_kala_vibhaga, self.vinipata_pratikara, self.karya_siddhi)
        if any(not str(v).strip() for v in text_fields) or not self.purusa_dravya:
            raise CharterError("PanchangaCharter requires all 5 Pañcāṅga fields and non-empty purusa_dravya.")


@dataclass(frozen=True)
class AnubandhaManifest:
    """4-field Vedāntasāra manifest every pluggable worker must declare."""

    adhikari: str
    visaya: str
    sambandha: List[str]
    prayojana: str

    def __post_init__(self) -> None:
        if any(not str(v).strip() for v in (self.adhikari, self.visaya, self.prayojana)) or not self.sambandha:
            raise CharterError("AnubandhaManifest requires adhikari, visaya, non-empty sambandha, and prayojana.")


@dataclass(frozen=True)
class WorkerSpec:
    """Isolated Adhyakṣa worker declaration with disjoint owned paths and explicit dependencies."""

    worker_id: str
    manifest: AnubandhaManifest
    owned_paths: Tuple[str, ...]
    depends_on: Tuple[str, ...] = ()
    pocket: Any = None
    seed_nodes: Tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)


def _norm_rel(path: str) -> str:
    norm = posixpath.normpath(path.replace("\\", "/")).rstrip("/")
    return "" if norm in (".", "") else norm


def paths_overlap(a: str, b: str) -> bool:
    """Returns True if two normalized relative paths are identical or nested."""
    na, nb = _norm_rel(a), _norm_rel(b)
    return bool(na and nb) and (na == nb or na.startswith(f"{nb}/") or nb.startswith(f"{na}/"))


def path_in_scope(path: str, owned: Tuple[str, ...]) -> bool:
    """Returns True if normalized path lies inside owned prefixes (blocks .. traversal)."""
    norm = _norm_rel(path)
    if not norm or norm.startswith(("/", "..")):
        return False
    return any(norm == po or norm.startswith(f"{po}/") for po in (_norm_rel(o) for o in owned) if po and not po.startswith(("/", "..")))
