"""Layer 1: Scriptural Tri-Kāla (Yoga Sūtra 3.13-3.16, Caraka 11.25 / Vimāna 8.94) & Chatur-Yuga (Manusmṛti 1.81-86, Parāśara 1.24)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Tuple

KalaPhase = Literal["BHUTA", "VARTAMANA", "BHAVISYA"]
YugaName = Literal["SATYA_YUGA", "TRETA_YUGA", "DVAPARA_YUGA", "KALI_YUGA"]

YUGA_CYCLE: Tuple[str, ...] = ("SATYA_YUGA", "TRETA_YUGA", "DVAPARA_YUGA", "KALI_YUGA")
YUGA_PROFILES: Dict[str, Dict[str, Any]] = {
    "SATYA_YUGA": {"dharma_padas": 4, "dharma_ratio": 1.00, "apaddharma_urgency": 0.25, "smrti_authority": "MANU", "min_witness_depth": 1},
    "TRETA_YUGA": {"dharma_padas": 3, "dharma_ratio": 0.75, "apaddharma_urgency": 0.50, "smrti_authority": "GAUTAMA", "min_witness_depth": 1},
    "DVAPARA_YUGA": {"dharma_padas": 2, "dharma_ratio": 0.50, "apaddharma_urgency": 0.75, "smrti_authority": "SANKHA_LIKHITA", "min_witness_depth": 2},
    "KALI_YUGA": {"dharma_padas": 1, "dharma_ratio": 0.25, "apaddharma_urgency": 1.00, "smrti_authority": "PARASARA", "min_witness_depth": 2},
}
# Yoga Sūtra 3.13-3.16: Pariṇāma-traya across Bhūta (atīta), Vartamāna, and Bhaviṣya (anāgata)
KALA_PHASE_WEIGHT: Dict[str, float] = {"BHUTA": 1.25, "VARTAMANA": 1.50, "BHAVISYA": 1.25}


@dataclass(frozen=True)
class TriKalaHorizon:
    """Pairs Nityaga Kāla (Yuga cycle) with Āvasthika Kāla (Pātra's Bhūta/Vartamāna/Bhaviṣya)."""

    yuga: YugaName
    bhuta_epoch: str
    vartamana_epoch: str
    bhavisya_epoch: str

    def prior_yugas(self) -> List[str]:
        return list(YUGA_CYCLE[: YUGA_CYCLE.index(self.yuga)])

    def next_yuga(self) -> str:
        return YUGA_CYCLE[(YUGA_CYCLE.index(self.yuga) + 1) % len(YUGA_CYCLE)]


def evaluate_trikala_timeline(
    store: Any,
    patra: str,
    sthala: str,
    horizon: TriKalaHorizon,
    coverage_fn: Any,
) -> Dict[str, Any]:
    """Caraka 11.25 tri-kālā Yukti: integrates Bhūta, Vartamāna, Bhaviṣya + Manusmṛti 1.85 Yuga scaling."""
    yuga_meta = YUGA_PROFILES[horizon.yuga]
    req_depth = int(yuga_meta["min_witness_depth"])
    phase_reports: Dict[str, Dict[str, Any]] = {}
    all_inhibited: set[str] = set()
    net_scores: Dict[str, float] = {}
    all_shallow: List[Any] = []

    for phase, epoch in (("BHUTA", horizon.bhuta_epoch), ("VARTAMANA", horizon.vartamana_epoch), ("BHAVISYA", horizon.bhavisya_epoch)):
        sub = store.query_patra_adhikaras(patra, sthala=sthala, kala=epoch)
        seeds = list(sub.nodes())
        cov = coverage_fn(sub, seeds, min_witness_depth=req_depth) if seeds else {"norm_scores": {}, "inhibited_nodes": [], "shallow_edges": []}
        w = KALA_PHASE_WEIGHT[phase]
        scaled = {k: round(v * w, 4) for k, v in cov.get("norm_scores", {}).items()}
        for k, v in scaled.items():
            net_scores[k] = round(net_scores.get(k, 0.0) + v, 4)
        all_inhibited.update(cov.get("inhibited_nodes", []))
        all_shallow.extend(cov.get("shallow_edges", []))
        phase_reports[phase] = {"epoch": epoch, "nodes": sub.number_of_nodes(), "edges": sub.number_of_edges(), "scores": scaled}

    recommended = sorted([(k, v) for k, v in net_scores.items() if k not in all_inhibited and v > 0], key=lambda kv: kv[1], reverse=True)
    return {
        "yuga": horizon.yuga,
        "yuga_profile": yuga_meta,
        "prior_yugas": horizon.prior_yugas(),
        "next_yuga": horizon.next_yuga(),
        "phases": phase_reports,
        "inhibited_nodes": sorted(all_inhibited),
        "shallow_edges": all_shallow,
        "meets_yuga_depth": len(all_shallow) == 0,
        "net_trikala_scores": net_scores,
        "recommended_actions": recommended,
    }
