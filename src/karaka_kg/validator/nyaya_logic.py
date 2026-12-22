"""Layer 2a: Deterministic Nyāya Sūtra 1.1.32 Pañcāvayava proof & 1.2.4-1.2.9 Hetvābhāsa taxonomy."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Mapping, Optional, Sequence

HetvabhasaCode = Literal[
    "SAVYABHICARA",   # NS 1.2.5: anaikāntika — inconclusive / ambiguous middle term
    "VIRUDDHA",       # NS 1.2.6: contradicts the very proposition it seeks to establish
    "PRAKARANASAMA",  # NS 1.2.7: counter-balanced by an equally strong competing reason (unsettled)
    "SADHYASAMA",     # NS 1.2.8: unproven premise requiring proof itself
    "KALATITA",       # NS 1.2.9: kālātyayāpadiṣṭa — mistimed / superseded by stronger live evidence
]


@dataclass(frozen=True)
class PancavayavaProof:
    """5-limb Nyāya Sūtra 1.1.32 proof trace for explainable KG answers and agent actions."""

    pratijna: str   # Proposition / claim
    hetu: str       # Reason / ground
    udaharana: str  # Corroborated example / invariant (vyāpti)
    upanaya: str    # Application to current context pocket / state
    nigamana: str   # Verified conclusion

    def __post_init__(self) -> None:
        if any(not str(getattr(self, f)).strip() for f in ("pratijna", "hetu", "udaharana", "upanaya", "nigamana")):
            raise ValueError("PancavayavaProof requires all 5 non-empty limbs (NS 1.1.32).")

    def format(self) -> str:
        return (
            f"Pratijñā: {self.pratijna}\n"
            f"Hetu: {self.hetu}\n"
            f"Udāharaṇa: {self.udaharana}\n"
            f"Upanaya: {self.upanaya}\n"
            f"Nigamana: {self.nigamana}"
        )


def classify_hetvabhasa(
    *,
    is_contradicted: bool = False,
    superseded_by_live_evidence: bool = False,
    has_unproven_premise: bool = False,
    has_counter_balanced_claim: bool = False,
    is_ambiguous: bool = False,
) -> List[HetvabhasaCode]:
    """Deterministically classifies Nyāya Sūtra 1.2.4-1.2.9 reasoning fallacies (strictest first)."""
    codes: List[HetvabhasaCode] = []
    if is_contradicted:
        codes.append("VIRUDDHA")
    if superseded_by_live_evidence:
        codes.append("KALATITA")
    if has_unproven_premise:
        codes.append("SADHYASAMA")
    if has_counter_balanced_claim:
        codes.append("PRAKARANASAMA")
    if is_ambiguous:
        codes.append("SAVYABHICARA")
    return codes


def build_proof(
    *,
    claim: str,
    reason: str,
    example: str,
    application: str,
    conclusion: Optional[str] = None,
    fallacies: Optional[List[HetvabhasaCode]] = None,
) -> PancavayavaProof:
    """Builds a 5-limb proof; raises ValueError when any Hetvābhāsa fallacy blocks soundness."""
    if fallacies:
        raise ValueError(f"Cannot build sound PancavayavaProof with Hetvābhāsa: {fallacies}")
    return PancavayavaProof(
        pratijna=claim,
        hetu=reason,
        udaharana=example,
        upanaya=application,
        nigamana=conclusion or f"Therefore, {claim}",
    )


def reconcile_samanvaya(claims: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """Brahma Sūtra 1.1.4 Samanvaya: harmonizes conflicting sources by pocket scope before invoking Bādha."""
    by_scope: Dict[str, set[str]] = {}
    for c in claims:
        scope = str(c.get("pocket_key", "default"))
        pol = str(c.get("polarity", "POSITIVE"))
        by_scope.setdefault(scope, set()).add(pol)
    conflicts = sorted(scope for scope, pols in by_scope.items() if "POSITIVE" in pols and "INHIBITORY" in pols)
    status = "BADHA_REQUIRED" if conflicts else "HARMONIZED"
    return {"status": status, "harmonized_scopes": sorted(s for s in by_scope if s not in conflicts), "conflict_scopes": conflicts}
