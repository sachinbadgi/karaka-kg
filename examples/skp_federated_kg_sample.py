"""Simulates generic ingestion of 3 external micro KGs (Sthala, Kāla, Pātra) into karaka-kg."""

from __future__ import annotations

import json

from karaka_kg.schema.models import TypeRegistry
from karaka_kg.store.graph_engine import build_kg
from karaka_kg.store.graph_store import InMemoryGraphStore
from karaka_kg.svts.generator import NetworkXMicroReader, SVTSGenerator
from karaka_kg.svts.spec_emitter import emit_svts_specs


def run_federated_simulation() -> None:
    g_macro = TypeRegistry()
    span = {"corpus_id": "charaka_skp", "line_range": "1", "token_start": 0, "token_end": 0}

    # 1. Core treatment anchor
    g_treatment = build_kg(
        nodes=[{"id": "Pred_Cikitsati", "label": "PredicateNode", "citation_span": span}],
        edges=[],
    )

    # 2. External Sthala (Location) Micro-KG: Bhumi-desa (external habitat) + Deha-desa (internal body locus)
    g_sthala = build_kg(
        nodes=[
            {"id": "Sthala_Anupa", "label": "NominalNode", "citation_span": span},
            {"id": "State_KledaVriddhi", "label": "NominalNode", "citation_span": span},
            {"id": "Remedy_RukshaUshna", "label": "NominalNode", "citation_span": span},
            {"id": "Deha_PranavahaSrotas", "label": "NominalNode", "citation_span": span},
            {"id": "Site_UrasLocus", "label": "NominalNode", "citation_span": span},
            {"id": "Therapy_SvedanaNasya", "label": "NominalNode", "citation_span": span},
        ],
        edges=[
            {"source": "Sthala_Anupa", "target": "State_KledaVriddhi", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span},
            {"source": "State_KledaVriddhi", "target": "Remedy_RukshaUshna", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span},
            {"source": "Deha_PranavahaSrotas", "target": "Site_UrasLocus", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span},
            {"source": "Site_UrasLocus", "target": "Therapy_SvedanaNasya", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span},
        ],
    )

    # 3. External Kāla (Time/Season) Micro-KG
    g_kala = build_kg(
        nodes=[
            {"id": "Kala_Varsha", "label": "NominalNode", "citation_span": span},
            {"id": "State_VataPrakopa", "label": "NominalNode", "citation_span": span},
            {"id": "Remedy_SnigdhaUshna", "label": "NominalNode", "citation_span": span},
        ],
        edges=[
            {"source": "Kala_Varsha", "target": "State_VataPrakopa", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span},
            {"source": "State_VataPrakopa", "target": "Remedy_SnigdhaUshna", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span},
        ],
    )

    # 4. External Pātra (Patient History) Micro-KG
    g_patra = build_kg(
        nodes=[
            {"id": "Patra_Rogi001", "label": "NominalNode", "citation_span": span},
            {"id": "Hist_PittaUlcer", "label": "NominalNode", "citation_span": span},
            {"id": "Modifier_MriduShitaAnupana", "label": "NominalNode", "citation_span": span},
        ],
        edges=[
            {"source": "Patra_Rogi001", "target": "Hist_PittaUlcer", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span},
            {"source": "Hist_PittaUlcer", "target": "Modifier_MriduShitaAnupana", "rel_type": "HAS_SAMBANDHA", "verification_status": "VERIFIED", "citation_span": span},
        ],
    )

    # Generically ingest all 3 external subgraphs into GraphStore under G_macro type conformance
    store = InMemoryGraphStore()
    tx = store.begin_tx()
    store.merge_subgraph(tx, g_treatment, g_macro)
    e_s = store.merge_subgraph(tx, g_sthala, g_macro)
    e_k = store.merge_subgraph(tx, g_kala, g_macro)
    e_p = store.merge_subgraph(tx, g_patra, g_macro)

    # Link Predicate -> Sthala (Bhumi + Deha) / Kāla / Pātra roots via HAS_KARAKA
    for target, role, sutra in (
        ("Sthala_Anupa", "ADHIKARANA", "1.4.45"),
        ("Deha_PranavahaSrotas", "ADHIKARANA", "1.4.45"),
        ("Kala_Varsha", "ADHIKARANA", "1.4.45"),
        ("Patra_Rogi001", "KARMA", "1.4.49"),
    ):
        store.upsert_edge(
            tx,
            "HAS_KARAKA",
            "Pred_Cikitsati",
            target,
            {"role": role, "sutra_ref": sutra, "verification_status": "VERIFIED", "citation_span": span},
        )
    store.commit_tx(tx)

    # Synthesize multi-hop SVTS reasoning tasks generically across all subgraphs
    svts = SVTSGenerator(g_macro, NetworkXMicroReader(store.graph))
    t_bhumi = svts.synthesize_task("T_BHUMI", "Sthala_Anupa", target_hops=2)
    t_deha = svts.synthesize_task("T_DEHA", "Deha_PranavahaSrotas", target_hops=2)
    t_kala = svts.synthesize_task("T_KALA", "Kala_Varsha", target_hops=2)
    t_patra = svts.synthesize_task("T_PATRA", "Patra_Rogi001", target_hops=2)
    specs = emit_svts_specs(store.graph, domain="FederatedSKP")

    print(
        json.dumps(
            {
                "ingested_edges": {"sthala": e_s, "kala": e_k, "patra": e_p, "total_nodes": store.graph.number_of_nodes()},
                "svts_paths": {
                    "bhumi_desha": {"hops": t_bhumi.hop_count, "target": sorted(t_bhumi.target_node_ids)},
                    "deha_desha": {"hops": t_deha.hop_count, "target": sorted(t_deha.target_node_ids)},
                    "kala": {"hops": t_kala.hop_count, "target": sorted(t_kala.target_node_ids)},
                    "patra": {"hops": t_patra.hop_count, "target": sorted(t_patra.target_node_ids)},
                },
                "emitted_svts_requirements": len(specs["what"]["nodes"]),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    run_federated_simulation()
