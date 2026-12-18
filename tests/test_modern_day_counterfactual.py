"""Counterfactual test: Rāma & Sītā Vanavāsa under present-day (kali_yuga/contemporary) norms."""

from __future__ import annotations

import networkx as nx

from karaka_kg.schema.models import ContextPocket, TypeRegistry
from karaka_kg.store.graph_engine import compute_query_coverage_subgraph
from karaka_kg.store.graph_store import InMemoryGraphStore


def test_modern_day_counterfactual_pocket_isolation_and_coverage() -> None:
    store = InMemoryGraphStore()
    g_macro = TypeRegistry()

    treta_pocket = ContextPocket(
        sthala="bhu_loka/ayodhya",
        kala="treta_yuga",
        patra="rama_and_sita",
        parampara="ikshvaku_dharma",
    )
    modern_pocket = ContextPocket(
        sthala="bhu_loka/modern_india",
        kala="kali_yuga/contemporary",
        patra="rama_and_sita",
        parampara="modern_constitutional_autonomy",
    )

    tx = store.begin_tx()
    treta_g = nx.DiGraph()
    treta_g.add_node("Pred_Treta_Vanavasa", label="PredicateNode", citation_span="valmiki:2.20")
    treta_g.add_node("Norm_Sahadharmini", label="NominalNode", citation_span="valmiki:2.27")
    treta_g.add_node("Ikshvaku_Command", label="NominalNode", citation_span="valmiki:2.18")
    treta_g.add_edge("Pred_Treta_Vanavasa", "Norm_Sahadharmini", rel_type="HAS_KARAKA", role="KARANA")
    treta_g.add_edge("Pred_Treta_Vanavasa", "Ikshvaku_Command", rel_type="HAS_KARAKA", role="APADANA")
    store.merge_subgraph(tx, treta_g, g_macro, pocket=treta_pocket, memory_tier="PRAMA")

    # Present-day pocket must remain completely isolated from Treta Yuga norms
    assert store.query_pocket(modern_pocket).number_of_edges() == 0

    modern_g = nx.DiGraph()
    nodes = [
        ("Predicate_Vanavasa_Decision", "PredicateNode", "constitution_in:art21"),
        ("Rama", "NominalNode", "modern_case:rama"),
        ("Sita", "NominalNode", "modern_case:sita"),
        ("Modern_India", "NominalNode", "census_in:2026"),
        ("Kali_Yuga_Contemporary", "NominalNode", "macro:Kali_Yuga_Contemporary"),
        ("MutualConsent", "NominalNode", "law_in:hma_autonomy"),
        ("IndividualAutonomy", "NominalNode", "constitution_in:art21"),
    ]
    for nid, lbl, span in nodes:
        modern_g.add_node(nid, label=lbl, citation_span=span)

    modern_g.add_edge("Predicate_Vanavasa_Decision", "Rama", rel_type="HAS_KARAKA", role="KARTA")
    modern_g.add_edge("Predicate_Vanavasa_Decision", "Sita", rel_type="HAS_KARAKA", role="KARMA")
    modern_g.add_edge("Predicate_Vanavasa_Decision", "Modern_India", rel_type="HAS_KARAKA", role="ADHIKARANA")
    modern_g.add_edge("Predicate_Vanavasa_Decision", "Kali_Yuga_Contemporary", rel_type="HAS_KARAKA", role="ADHIKARANA")
    modern_g.add_edge("Predicate_Vanavasa_Decision", "MutualConsent", rel_type="HAS_KARAKA", role="KARANA")
    modern_g.add_edge("MutualConsent", "IndividualAutonomy", rel_type="HAS_SAMBANDHA", role="SAMBANDHA")
    store.merge_subgraph(tx, modern_g, g_macro, pocket=modern_pocket, memory_tier="PRAMA")

    modern_sub = store.query_pocket(modern_pocket)
    assert "MutualConsent" in modern_sub
    assert "IndividualAutonomy" in modern_sub
    assert "Norm_Sahadharmini" not in modern_sub
    assert "Ikshvaku_Command" not in modern_sub

    cov = compute_query_coverage_subgraph(
        modern_sub,
        [
            "Predicate_Vanavasa_Decision",
            "Rama",
            "Sita",
            "Modern_India",
            "Kali_Yuga_Contemporary",
            "MutualConsent",
            "IndividualAutonomy",
        ],
        top_k=10,
    )
    assert cov["is_unified"] is True
    assert cov["coverage_ratio"] == 1.0
