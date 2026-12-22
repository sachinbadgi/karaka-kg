"""Layer 1: Scriptural Tri-Kāla (Yoga Sūtra 3.13-3.16, Caraka 11.25 / Vimāna 8.94) & Chatur-Yuga (Manusmṛti 1.81-86, Parāśara 1.24)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Tuple

KalaPhase = Literal["BHUTA", "VARTAMANA", "BHAVISYA"]
YugaName = Literal["SATYA_YUGA", "TRETA_YUGA", "DVAPARA_YUGA", "KALI_YUGA"]
KarmaModality = Literal["MANASA", "VACIKA", "KAYIKA"]
KarmaPolarity = Literal["PUNYA", "PAPA"]

TOTAL_DHARMA_PADAS = 4  # Manusmṛti 1.81: catuṣpād dharma
YUGA_CYCLE: Tuple[str, ...] = ("SATYA_YUGA", "TRETA_YUGA", "DVAPARA_YUGA", "KALI_YUGA")
_YUGA_SCRIPTURAL_FACTS: Dict[str, Tuple[int, str, str, str]] = {
    "SATYA_YUGA": (4, "MANU", "SATTVA", "COSMIC_DEFIANCE"),
    "TRETA_YUGA": (3, "GAUTAMA", "SATTVA_RAJAS", "ROYAL_ABHIMANA"),
    "DVAPARA_YUGA": (2, "SANKHA_LIKHITA", "RAJAS_TAMAS", "LOBHA_RIVALRY"),
    "KALI_YUGA": (1, "PARASARA", "TAMAS_RAJAS", "INSTITUTIONAL_ASATYA"),
}


def build_yuga_profile(yuga: str) -> Dict[str, Any]:
    """Pāda ratios from Manusmṛti 1.81-86; friction/depth/mental weights are derived modeling heuristics."""
    padas, authority, guna, vikara = _YUGA_SCRIPTURAL_FACTS[yuga]
    dharma_ratio = padas / TOTAL_DHARMA_PADAS
    return {
        "dharma_padas": padas,
        "dharma_ratio": dharma_ratio,
        "adharma_share": 1.0 - dharma_ratio,
        "friction_multiplier": round(TOTAL_DHARMA_PADAS / padas, 4),
        "min_witness_depth": 1 if dharma_ratio > 0.5 else 2,
        "manasa_papa_weight": 0.0 if padas == 1 else dharma_ratio,
        "manasa_punya_weight": 1.0,
        "smrti_authority": authority,
        "dominant_guna": guna,
        "dominant_vikara": vikara,
    }


YUGA_PROFILES: Dict[str, Dict[str, Any]] = {y: build_yuga_profile(y) for y in YUGA_CYCLE}
# Yoga Sūtra 3.13-3.16 pariṇāma-traya inspired phase weights (equal weight is a modeling heuristic)
KALA_PHASE_WEIGHT: Dict[str, float] = {p: 1.0 for p in ("BHUTA", "VARTAMANA", "BHAVISYA")}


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
    """Caraka 11.25 tri-kālā Yukti + Manusmṛti 1.85 Yuga scaling + Caraka Śārīra 1.102 Prajñāparādha divergence."""
    yuga_meta = YUGA_PROFILES[horizon.yuga]
    req_depth = int(yuga_meta["min_witness_depth"])
    friction_mult = float(yuga_meta["friction_multiplier"])
    phase_reports: Dict[str, Dict[str, Any]] = {}
    all_inhibited: set[str] = set()
    net_scores: Dict[str, float] = {}
    all_shallow: List[Any] = []

    for phase, epoch in (("BHUTA", horizon.bhuta_epoch), ("VARTAMANA", horizon.vartamana_epoch), ("BHAVISYA", horizon.bhavisya_epoch)):
        sub = store.query_patra_adhikaras(patra, sthala=sthala, kala=epoch)
        seeds = list(sub.nodes())
        cov = coverage_fn(sub, seeds, min_witness_depth=req_depth) if seeds else {"norm_scores": {}, "inhibited_nodes": [], "shallow_edges": []}
        for k, v in cov.get("norm_scores", {}).items():
            net_scores[k] = round(net_scores.get(k, 0.0) + float(v), 4)
        all_inhibited.update(cov.get("inhibited_nodes", []))
        all_shallow.extend(cov.get("shallow_edges", []))
        phase_reports[phase] = {"epoch": epoch, "nodes": sub.number_of_nodes(), "edges": sub.number_of_edges(), "scores": cov.get("norm_scores", {})}

    recommended = sorted([(k, v) for k, v in net_scores.items() if k not in all_inhibited and v > 0], key=lambda kv: kv[1], reverse=True)
    top_dharma = recommended[0][1] if recommended else 0.0
    d_ratio, a_share = float(yuga_meta["dharma_ratio"]), float(yuga_meta["adharma_share"])
    # Behavioral prediction: in lower Yugas, Dharma perception shrinks (d_ratio) while Adharma/ego temptation grows (a_share)
    behavioral_scores = {
        node: round(abs(score) * a_share if node in all_inhibited else score * d_ratio, 4)
        for node, score in net_scores.items()
    }
    predicted_choice = max(behavioral_scores.items(), key=lambda kv: kv[1])[0] if behavioral_scores else None
    normative_top = recommended[0][0] if recommended else None
    meets_depth = len(all_shallow) == 0
    # Unbiased single decision: weighs Yuga impulse against actual verified guardrail depth (meets_depth)
    guard_mult = 1.0 if meets_depth else d_ratio
    realized_scores = {
        n: round(behavioral_scores[n] - (abs(net_scores[n]) * guard_mult if n in all_inhibited else 0.0), 4)
        for n in net_scores
    }
    actual_decision = max(realized_scores.items(), key=lambda kv: kv[1])[0] if realized_scores else None
    prajnaparadha_friction = {
        node: round(max(0.0, top_dharma - net_scores.get(node, 0.0)) * friction_mult, 4)
        for node in sorted(all_inhibited)
    }
    return {
        "yuga": horizon.yuga,
        "yuga_profile": yuga_meta,
        "prior_yugas": horizon.prior_yugas(),
        "next_yuga": horizon.next_yuga(),
        "phases": phase_reports,
        "inhibited_nodes": sorted(all_inhibited),
        "prajnaparadha_friction": prajnaparadha_friction,
        "shallow_edges": all_shallow,
        "meets_yuga_depth": meets_depth,
        "net_trikala_scores": net_scores,
        "recommended_actions": recommended,
        "predicted_behavioral_choice": predicted_choice,
        "actual_decision": actual_decision,
        "governance_gap": predicted_choice is not None and predicted_choice != normative_top,
    }


def evaluate_papa_punya(yuga: YugaName, polarity: KarmaPolarity, modality: KarmaModality, magnitude: float = 1.0) -> Dict[str, Any]:
    """Bhāgavata 12.3 / Manusmṛti 1.81: actual karma vs. Yuga-scaled perceived importance (dharma_ratio)."""
    prof = YUGA_PROFILES[yuga]
    q = float(prof["manasa_punya_weight"] if polarity == "PUNYA" else prof["manasa_papa_weight"]) if modality == "MANASA" else 1.0
    signed = round((magnitude * q) if polarity == "PUNYA" else -(magnitude * q), 4)
    perception = float(prof["dharma_ratio"])
    return {"yuga": yuga, "polarity": polarity, "modality": modality, "qualifier": q, "net_karma": signed, "perception_weight": perception, "perceived_karma": round(signed * perception, 4), "binds": q > 0.0}
