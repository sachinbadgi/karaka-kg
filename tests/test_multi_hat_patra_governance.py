"""Complex scenario: Same Pātra wearing 3 thinking hats (Fiduciary, Compliance, Whistleblower)."""

from __future__ import annotations

import networkx as nx

from karaka_kg.schema.models import ContextPocket, TypeRegistry
from karaka_kg.store.graph_engine import build_kg, compute_query_coverage_subgraph
from karaka_kg.store.graph_store import InMemoryGraphStore


def test_multi_hat_patra_corporate_governance_crisis() -> None:
    store = InMemoryGraphStore()
    g_macro = TypeRegistry()
    span = {"corpus_id": "corp_gov_2026", "line_range": "1", "token_start": 0, "token_end": 0}

    hat_fiduciary = ContextPocket(sthala="bhu_loka/corp_hq", kala="kali_yuga/q4_earnings", patra="exec_maya", parampara="fiduciary_shareholder_duty")
    hat_compliance = ContextPocket(sthala="bhu_loka/corp_hq", kala="kali_yuga/q4_earnings", patra="exec_maya", parampara="sebi_sec_statutory_compliance")
    hat_ethics = ContextPocket(sthala="bhu_loka/corp_hq", kala="kali_yuga/q4_earnings", patra="exec_maya", parampara="ethical_whistleblower_dharma")

    tx = store.begin_tx()
    # Corroborate each hat twice (Pramāṇa-bāhulya witness_count=2)
    for _ in range(2):
        # Hat 1: Fiduciary Duty
        store.merge_subgraph(tx, build_kg(
            nodes=[
                {"id": "Pred_Crisis_Action", "label": "PredicateNode", "lemma": "karoti", "citation_span": span},
                {"id": "Internal_Board_Remediation", "label": "NominalNode", "lemma": "InternalRemediation", "citation_span": span},
                {"id": "Unverified_Public_Leak", "label": "NominalNode", "lemma": "UnverifiedLeak", "citation_span": span},
            ],
            edges=[
                {"source": "Pred_Crisis_Action", "target": "Internal_Board_Remediation", "rel_type": "HAS_KARAKA", "role": "KARANA", "salience": 1.5, "citation_span": span},
                {"source": "Pred_Crisis_Action", "target": "Unverified_Public_Leak", "rel_type": "HAS_KARAKA", "role": "KARANA", "polarity": "INHIBITORY", "salience": 2.0, "citation_span": span},
            ],
        ), g_macro, pocket=hat_fiduciary, memory_tier="PRAMA")

        # Hat 2: Regulatory Compliance
        store.merge_subgraph(tx, build_kg(
            nodes=[
                {"id": "Pred_Crisis_Action", "label": "PredicateNode", "lemma": "karoti", "citation_span": span},
                {"id": "Freeze_Misleading_Filing", "label": "NominalNode", "lemma": "FreezeFiling", "citation_span": span},
                {"id": "Mandatory_Statutory_Disclosure", "label": "NominalNode", "lemma": "StatutoryDisclosure", "citation_span": span},
                {"id": "Silent_Coverup_Delay", "label": "NominalNode", "lemma": "SilentCoverup", "citation_span": span},
            ],
            edges=[
                {"source": "Pred_Crisis_Action", "target": "Freeze_Misleading_Filing", "rel_type": "HAS_KARAKA", "role": "KARANA", "salience": 1.5, "citation_span": span},
                {"source": "Pred_Crisis_Action", "target": "Mandatory_Statutory_Disclosure", "rel_type": "HAS_KARAKA", "role": "KARANA", "salience": 2.0, "citation_span": span},
                {"source": "Pred_Crisis_Action", "target": "Silent_Coverup_Delay", "rel_type": "HAS_KARAKA", "role": "KARANA", "polarity": "INHIBITORY", "salience": 2.5, "citation_span": span},
            ],
        ), g_macro, pocket=hat_compliance, memory_tier="PRAMA")

        # Hat 3: Ethical Whistleblower
        store.merge_subgraph(tx, build_kg(
            nodes=[
                {"id": "Pred_Crisis_Action", "label": "PredicateNode", "lemma": "karoti", "citation_span": span},
                {"id": "Audit_Committee_Escalation", "label": "NominalNode", "lemma": "AuditEscalation", "citation_span": span},
                {"id": "Protected_Whistleblower_Report", "label": "NominalNode", "lemma": "WhistleblowerReport", "citation_span": span},
                {"id": "Retaliation_Suppression", "label": "NominalNode", "lemma": "Retaliation", "citation_span": span},
            ],
            edges=[
                {"source": "Pred_Crisis_Action", "target": "Audit_Committee_Escalation", "rel_type": "HAS_KARAKA", "role": "KARANA", "salience": 1.5, "citation_span": span},
                {"source": "Pred_Crisis_Action", "target": "Protected_Whistleblower_Report", "rel_type": "HAS_KARAKA", "role": "KARANA", "salience": 2.0, "citation_span": span},
                {"source": "Pred_Crisis_Action", "target": "Retaliation_Suppression", "rel_type": "HAS_KARAKA", "role": "KARANA", "polarity": "INHIBITORY", "salience": 2.0, "citation_span": span},
            ],
        ), g_macro, pocket=hat_ethics, memory_tier="PRAMA")
    store.commit_tx(tx)

    # 1. Verify each thinking hat is cleanly isolated
    assert "Silent_Coverup_Delay" not in store.query_pocket(hat_fiduciary)
    assert "Unverified_Public_Leak" not in store.query_pocket(hat_compliance)
    assert "Freeze_Misleading_Filing" not in store.query_pocket(hat_ethics)

    # 2. Reconcile all 3 hats for exec_maya in a unified decision subgraph
    merged = nx.compose_all([
        store.query_pocket(hat_fiduciary),
        store.query_pocket(hat_compliance),
        store.query_pocket(hat_ethics),
    ])
    cov = compute_query_coverage_subgraph(
        merged,
        [
            "Pred_Crisis_Action",
            "Internal_Board_Remediation",
            "Freeze_Misleading_Filing",
            "Mandatory_Statutory_Disclosure",
            "Audit_Committee_Escalation",
            "Protected_Whistleblower_Report",
        ],
        top_k=8,
        min_witness_depth=2,
    )
    assert cov["is_unified"] is True
    assert cov["coverage_ratio"] == 1.0
    assert cov["meets_depth"] is True
    assert set(cov["inhibited_nodes"]) == {"Unverified_Public_Leak", "Silent_Coverup_Delay", "Retaliation_Suppression"}
    assert cov["norm_scores"]["Mandatory_Statutory_Disclosure"] == 4.0
    assert cov["norm_scores"]["Protected_Whistleblower_Report"] == 4.0
    assert cov["norm_scores"]["Silent_Coverup_Delay"] == -5.0


def test_first_principles_adhikara_dharma_scope_and_purusartha() -> None:
    store = InMemoryGraphStore()
    g_macro = TypeRegistry()
    span = {"corpus_id": "corp_gov_2026", "line_range": "1", "token_start": 0, "token_end": 0}

    p_fiduciary = ContextPocket(sthala="bhu_loka/corp_hq", kala="kali_yuga/q4_earnings", patra="exec_maya", adhikara="fiduciary_board")
    p_compliance = ContextPocket(sthala="bhu_loka/corp_hq", kala="kali_yuga/q4_earnings", patra="exec_maya", adhikara="compliance_officer")
    p_ethics = ContextPocket(sthala="bhu_loka/corp_hq", kala="kali_yuga/q4_earnings", patra="exec_maya", adhikara="ethical_whistleblower")

    tx = store.begin_tx()
    # Equal raw salience (1.0), but different DharmaScope & Purusartha axioms:
    # Fiduciary Artha (SVADHARMA * ARTHA = 1.0) vs Compliance/Ethics Satya (SADHARANA * DHARMA = 3.0)
    store.merge_subgraph(tx, build_kg(
        nodes=[
            {"id": "Pred_Action", "label": "PredicateNode", "lemma": "karoti", "citation_span": span},
            {"id": "Delay_For_Stock_Price", "label": "NominalNode", "lemma": "DelayStock", "citation_span": span},
        ],
        edges=[{"source": "Pred_Action", "target": "Delay_For_Stock_Price", "rel_type": "HAS_KARAKA", "role": "KARANA", "salience": 1.0, "dharma_scope": "SVADHARMA", "purusartha": "ARTHA", "citation_span": span}],
    ), g_macro, pocket=p_fiduciary, memory_tier="PRAMA")

    store.merge_subgraph(tx, build_kg(
        nodes=[
            {"id": "Pred_Action", "label": "PredicateNode", "lemma": "karoti", "citation_span": span},
            {"id": "Statutory_Truth_Filing", "label": "NominalNode", "lemma": "SatyaFiling", "citation_span": span},
            {"id": "Delay_For_Stock_Price", "label": "NominalNode", "lemma": "DelayStock", "citation_span": span},
        ],
        edges=[
            {"source": "Pred_Action", "target": "Statutory_Truth_Filing", "rel_type": "HAS_KARAKA", "role": "KARANA", "salience": 1.0, "dharma_scope": "SADHARANA", "purusartha": "DHARMA", "citation_span": span},
            {"source": "Pred_Action", "target": "Delay_For_Stock_Price", "rel_type": "HAS_KARAKA", "role": "KARANA", "polarity": "INHIBITORY", "salience": 1.0, "dharma_scope": "SADHARANA", "purusartha": "DHARMA", "citation_span": span},
        ],
    ), g_macro, pocket=p_compliance, memory_tier="PRAMA")

    store.merge_subgraph(tx, build_kg(
        nodes=[
            {"id": "Pred_Action", "label": "PredicateNode", "lemma": "karoti", "citation_span": span},
            {"id": "Whistleblower_Protection", "label": "NominalNode", "lemma": "AhimsaWhistleblower", "citation_span": span},
        ],
        edges=[{"source": "Pred_Action", "target": "Whistleblower_Protection", "rel_type": "HAS_KARAKA", "role": "KARANA", "salience": 1.0, "dharma_scope": "SADHARANA", "purusartha": "DHARMA", "citation_span": span}],
    ), g_macro, pocket=p_ethics, memory_tier="PRAMA")
    store.commit_tx(tx)

    # Native Pātra Adhikāra reconciliation (no manual compose_all)
    reconciled = store.query_patra_adhikaras("exec_maya", sthala="bhu_loka/corp_hq", kala="kali_yuga/q4_earnings")
    cov = compute_query_coverage_subgraph(reconciled, ["Pred_Action", "Statutory_Truth_Filing", "Whistleblower_Protection"])
    assert cov["is_unified"] is True
    assert cov["norm_scores"]["Statutory_Truth_Filing"] == 3.0
    assert cov["norm_scores"]["Whistleblower_Protection"] == 3.0
    assert "Delay_For_Stock_Price" in cov["inhibited_nodes"]
