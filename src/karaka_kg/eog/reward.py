"""Layer 3a: Deterministic reward calculator for Evolve-on-Graph (EoG) RL rollouts."""

from __future__ import annotations

from typing import Set
from karaka_kg.svts.generator import SVTSTask


class EoGRewardCalculator:
    """Computes deterministic composite rewards for EoG RL rollouts."""

    def __init__(
        self,
        w_acc: float = 0.50,
        w_path: float = 0.20,
        w_cite: float = 0.20,
        w_eff: float = 0.10,
    ) -> None:
        self.w_acc = w_acc
        self.w_path = w_path
        self.w_cite = w_cite
        self.w_eff = w_eff

    def compute_reward(
        self,
        task: SVTSTask,
        predicted_targets: Set[str],
        valid_hop_ratio: float,
        citation_verified: bool,
        num_steps: int,
        *,
        mahavrata_violated: bool = False,
        indirect_complicity: bool = False,
        badha_veto_count: int = 0,
    ) -> float:
        """Śreyas > Preyas (Kaṭha Up. 1.2.1-2), YS 2.34 complicity, & citation gate."""
        if not citation_verified or mahavrata_violated or indirect_complicity or badha_veto_count > 0:
            return 0.0
        intersection = len(task.target_node_ids & predicted_targets)
        union = len(task.target_node_ids | predicted_targets)
        r_acc = intersection / union if union > 0 else 0.0
        r_path = max(0.0, min(1.0, valid_hop_ratio))
        optimal = max(1, task.hop_count)
        r_eff = 1.0 / (1.0 + max(0, num_steps - optimal))
        return round(
            self.w_acc * r_acc + self.w_path * r_path + self.w_cite * 1.0 + self.w_eff * r_eff,
            4,
        )
