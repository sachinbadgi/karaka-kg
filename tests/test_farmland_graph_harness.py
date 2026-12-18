"""Graph Harness verification tests generated from the populated What, How, and How-Code graphs."""

from __future__ import annotations

import json
from pathlib import Path

import networkx as nx
import pytest
import yaml

from karaka_kg.eog.reward import EoGRewardCalculator
from karaka_kg.schema.models import TypeRegistry
from karaka_kg.store.graph_engine import (
    compute_query_coverage_subgraph,
    validate_dag,
    validate_entity_fsm,
)
from karaka_kg.svts.generator import NetworkXMicroReader, SVTSGenerator
from karaka_kg.svts.spec_emitter import emit_svts_specs

ROOT = Path(__file__).resolve().parent.parent
HARNESS_YAML = ROOT / "schemas" / "farmland_graph_harness_v1.yaml"
SNAPSHOT_JSON = ROOT / "examples" / "pune_sangli_kg_snapshot.json"
PROJECTION_JSON = ROOT / "examples" / "farmland_what_how_code_graphs.json"


def _load_snapshot_graph() -> nx.DiGraph:
    snap = json.loads(SNAPSHOT_JSON.read_text(encoding="utf-8"))
    g = nx.DiGraph()
    for n in snap["nodes"]:
        g.add_node(n["id"], **{k: v for k, v in n.items() if k != "id"})
    for e in snap["edges"]:
        g.add_edge(e["src"], e["dst"], **{k: v for k, v in e.items() if k not in ("src", "dst")})
    return g


def test_harness_yaml_fsm_liveness() -> None:
    cfg = yaml.safe_load(HARNESS_YAML.read_text(encoding="utf-8"))
    sm = cfg["state_machine"]
    transitions = [(src, dst) for src, targets in sm["transitions"].items() for dst in targets]
    report = validate_entity_fsm(sm["states"], transitions, sm["terminal"])
    assert report["is_live"] is True
    assert report["sink_nodes"] == []
    assert report["unrecoverable_states"] == []
    assert report["unknown_states"] == []


def test_populated_kg_dag_macro_and_witness_depth() -> None:
    g = _load_snapshot_graph()
    validate_dag(g)

    t_reg = TypeRegistry()
    for _, ndata in g.nodes(data=True):
        assert ndata.get("label") in t_reg.node_labels
    for u, v, edata in g.edges(data=True):
        assert t_reg.is_valid_edge_type(
            str(g.nodes[u].get("label", "")),
            str(edata.get("rel_type", "")),
            str(g.nodes[v].get("label", "")),
        )

    seeds = [n for n, d in g.nodes(data=True) if d.get("label") == "PredicateNode"]
    cov = compute_query_coverage_subgraph(g, seeds, min_witness_depth=2)
    assert cov["is_unified"] is True
    assert cov["coverage_ratio"] == 1.0
    assert cov["meets_depth"] is True
    assert cov["shallow_edges"] == []


def test_svts_spec_emitter_projection() -> None:
    g = _load_snapshot_graph()
    specs = emit_svts_specs(g, domain="MaharashtraFarmland")
    assert len(specs["how"]["edges"]) == 79
    assert len(specs["what"]["bindings"]) == 79 + 285


def test_karaka_kg_isolated_to_property_domain() -> None:
    snap = json.loads(SNAPSHOT_JSON.read_text(encoding="utf-8"))
    surfaces = [str(n.get("surface_form", "")) for n in snap["nodes"]]
    for app_prefix in ("REQ_09", "REQ_10", "REQ_11", "CFG_ACTIVE_ROLE", "CFG_PII_REDACTION_MODE"):
        assert not any(app_prefix in s for s in surfaces), f"App concern leaked into Property KG: {app_prefix}"


def test_what_how_code_projection_and_repo_files_exist() -> None:
    proj = json.loads(PROJECTION_JSON.read_text(encoding="utf-8"))
    what_labels = {n["label"] for n in proj["what_graph"]["nodes"]}
    how_labels = {n["label"] for n in proj["how_graph"]["nodes"]}
    assert {"Persona", "Entitlement", "UserJourney", "UXScreen", "DomainOracleRef"} <= what_labels
    assert {"HarnessState", "ApiEndpoint", "DataStore", "AsyncWorker", "SecurityMiddleware", "DomainAdapter"} <= how_labels

    hc = proj["how_code_graph"]
    assert hc["dag_valid"] is True

    hc_g = nx.DiGraph()
    for node in hc["nodes"]:
        hc_g.add_node(node["id"], **node)
        if node["label"] in ("CodeModule", "TestSuite") and node.get("status") == "IMPLEMENTED":
            assert (ROOT / node["path"]).exists(), f"Missing referenced file: {node['path']}"
    for edge in hc["edges"]:
        hc_g.add_edge(edge["src"], edge["dst"], rel_type=edge["rel_type"])
    validate_dag(hc_g)


@pytest.mark.parametrize(
    "app_comp",
    [
        "DOMAIN:karaka_kg_property",
        "ADAPTER:KarakaPropertyDomainAdapter",
        "UX_SCREEN:CONFIGURATOR",
        "UX_SCREEN:DILIGENCE_DRAWER",
        "API:/api/v1/search",
        "DB:SQLite_PostGIS_Parcels",
        "WORKER:PortalCrawlerQueue",
        "SEC:JWT_RBAC_Guard",
    ],
)
def test_app_component_bound_in_how_code_graph(app_comp: str) -> None:
    proj = json.loads(PROJECTION_JSON.read_text(encoding="utf-8"))
    edges = proj["how_code_graph"]["edges"]
    bound_symbols = [e["dst"] for e in edges if e["src"] == app_comp and e["rel_type"] == "IMPLEMENTED_BY"]
    assert len(bound_symbols) >= 1


def test_svts_and_eog_rewards_across_all_predicates() -> None:
    g = _load_snapshot_graph()
    svts = SVTSGenerator(TypeRegistry(), NetworkXMicroReader(g))
    calc = EoGRewardCalculator()
    seeds = [n for n, d in g.nodes(data=True) if d.get("label") == "PredicateNode"]
    assert len(seeds) == 79
    for idx, seed in enumerate(seeds):
        task = svts.synthesize_task(f"TEST_SVTS_{idx}", seed, target_hops=2)
        assert task.target_node_ids
        reward = calc.compute_reward(
            task=task,
            predicted_targets=set(task.target_node_ids),
            valid_hop_ratio=1.0,
            citation_verified=bool(task.gold_citations),
            num_steps=max(1, task.hop_count),
        )
        assert reward == 1.0
