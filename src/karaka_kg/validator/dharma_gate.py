"""Layer 2a: Mahāvrata (YS 2.31), complicity (YS 2.34), Ātmaupamya (MBh 13.114.8), & graduated Daṇḍa (MS 8.129/337/11.45)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, Literal, Mapping, Set, Tuple

DandaTier = Literal["VAGDANDA", "DHIGDANDA", "DHANADANDA", "VADHADANDA"]
_TIERS: Tuple[DandaTier, ...] = ("VAGDANDA", "DHIGDANDA", "DHANADANDA", "VADHADANDA")
_PRAYASCITTA: Dict[DandaTier, str] = {
    "VAGDANDA": "lint_fix_and_retry",
    "DHIGDANDA": "quarantine_and_rewitness",
    "DHANADANDA": "reward_reset_and_rollback",
    "VADHADANDA": "revoke_capability_and_escalate",
}


@dataclass(frozen=True)
class DandaVerdict:
    """Graduated enforcement outcome with privilege-scaled severity and Prāyaścitta remediation."""

    tier: DandaTier
    severity: int
    prayascitta: str
    intentional: bool


def check_mahavrata_override(
    base_scope: str,
    base_polarity: str,
    override_scope: str,
    has_emergency_proof: bool = False,
) -> Tuple[bool, str]:
    """YS 2.31 & MS 10.83: SADHARANA INHIBITORY vetoes cannot be overridden by role/place/time/APADDHARMA."""
    if base_polarity == "INHIBITORY" and base_scope == "SADHARANA":
        return False, "MAHAVRATA_VIOLATION: SADHARANA INHIBITORY veto cannot be overridden (YS 2.31)."
    if override_scope == "APADDHARMA" and not has_emergency_proof:
        return False, "APADDHARMA_UNPROVEN: emergency_proof required to relax SVADHARMA (MS 10.104)."
    return True, "ALLOWED"


def propagate_complicity(
    direct_harm_nodes: Iterable[str],
    depends_on_map: Mapping[str, Iterable[str]],
    approved_nodes: Iterable[str] = (),
) -> Set[str]:
    """YS 2.34: propagates liability across kṛta (direct), kārita (delegating), and anumoditā (approving)."""
    tainted: Set[str] = set(direct_harm_nodes) | set(approved_nodes)
    changed = True
    while changed:
        changed = False
        for actor, deps in depends_on_map.items():
            if actor not in tainted and any(d in tainted for d in deps):
                tainted.add(actor)
                changed = True
    return tainted


def evaluate_danda(
    *,
    mahavrata_violated: bool = False,
    repeat_count: int = 0,
    privilege_level: int = 1,
    intentional: bool = False,
) -> DandaVerdict:
    """MS 8.129 graduated daṇḍa, MS 8.337-338 privilege scaling, MS 11.45 intent distinction."""
    base = 3 if (mahavrata_violated and intentional) else (2 if mahavrata_violated else min(2, max(0, repeat_count)))
    idx = min(3, base + (1 if intentional and not mahavrata_violated else 0) + (1 if privilege_level >= 3 and repeat_count > 0 else 0))
    tier = _TIERS[idx]
    severity = (idx + 1) * max(1, privilege_level) * (2 if intentional else 1)
    return DandaVerdict(tier=tier, severity=severity, prayascitta=_PRAYASCITTA[tier], intentional=intentional)


def check_atmaupamya_symmetry(verdict_for_a: bool, verdict_for_b: bool) -> bool:
    """MBh 13.114.8 & BG 6.32: swapping equally situated parties must yield identical ethical verdicts."""
    return bool(verdict_for_a) == bool(verdict_for_b)
