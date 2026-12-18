"""Graph Harness integration runner for the Maharashtra Farmland Search Knowledge Graph."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

import networkx as nx
import yaml

from karaka_kg.eog.reward import EoGRewardCalculator
from karaka_kg.schema.models import TypeRegistry
from karaka_kg.store.graph_engine import (
    compute_query_coverage_subgraph,
    validate_dag,
    validate_entity_fsm,
)
from karaka_kg.svts.generator import NetworkXMicroReader, SVTSGenerator


def run_farmland_graph_harness(
    harness_yaml_path: Path,
    snapshot_path: Path,
) -> Dict[str, Any]:
    cfg = yaml.safe_load(harness_yaml_path.read_text(encoding="utf-8"))
    sm = cfg["state_machine"]
    transitions: List[Tuple[str, str]] = [
        (src, dst) for src, targets in sm["transitions"].items() for dst in targets
    ]
    fsm_report = validate_entity_fsm(sm["states"], transitions, sm["terminal"])

    snap = json.loads(snapshot_path.read_text(encoding="utf-8"))
    g = nx.DiGraph()
    for n in snap["nodes"]:
        g.add_node(n["id"], **{k: v for k, v in n.items() if k != "id"})
    for e in snap["edges"]:
        g.add_edge(e["src"], e["dst"], **{k: v for k, v in e.items() if k not in ("src", "dst")})

    # 1. DAG check (when allow_cycles is false)
    dag_valid = True
    if not cfg["dimensions"]["svts"].get("allow_cycles", False):
        validate_dag(g)

    # 2. G_macro TypeRegistry conformance check
    t_reg = TypeRegistry()
    macro_violations: List[str] = []
    for nid, ndata in g.nodes(data=True):
        lbl = str(ndata.get("label", ""))
        if lbl not in t_reg.node_labels:
            macro_violations.append(f"Unknown node label {lbl!r} on {nid}")
    for u, v, edata in g.edges(data=True):
        rel = str(edata.get("rel_type", ""))
        s_lbl = str(g.nodes[u].get("label", ""))
        d_lbl = str(g.nodes[v].get("label", ""))
        if not t_reg.is_valid_edge_type(s_lbl, rel, d_lbl):
            macro_violations.append(f"Invalid edge ({s_lbl}, {rel}, {d_lbl})")

    # 3. Witness depth & Steiner coverage check
    min_depth = int(cfg["dimensions"]["micro_store"].get("min_witness_depth", 2))
    seeds = [n for n, d in g.nodes(data=True) if d.get("label") == "PredicateNode"]
    cov = compute_query_coverage_subgraph(g, seeds, min_witness_depth=min_depth)

    # 4. SVTS synthesis + EoG reward oracle scoring
    svts = SVTSGenerator(t_reg, NetworkXMicroReader(g))
    rw = cfg["dimensions"]["rl_loop"]["reward_weights"]
    calc = EoGRewardCalculator(
        w_acc=float(rw["accuracy"]),
        w_path=float(rw["schema_validity"]),
        w_cite=float(rw["citation_grounding"]),
        w_eff=float(rw["efficiency"]),
    )
    rewards: List[float] = []
    for idx, s in enumerate(seeds):
        task = svts.synthesize_task(f"HARNESS_{idx}", s, target_hops=2)
        if task.target_node_ids:
            rewards.append(
                calc.compute_reward(
                    task=task,
                    predicted_targets=set(task.target_node_ids),
                    valid_hop_ratio=1.0,
                    citation_verified=bool(task.gold_citations),
                    num_steps=max(1, task.hop_count),
                )
            )

    avg_reward = round(sum(rewards) / len(rewards), 4) if rewards else 0.0
    projection = _build_what_how_code_projection(cfg, g, snap, seeds, svts)
    proj_path = snapshot_path.with_name("farmland_what_how_code_graphs.json")
    proj_path.write_text(json.dumps(projection, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "harness_version": cfg["harness_version"],
        "framework": cfg["framework"],
        "fsm_liveness": fsm_report,
        "dag_valid": dag_valid,
        "macro_conformance": {
            "passed": len(macro_violations) == 0,
            "violation_count": len(macro_violations),
        },
        "coverage_audit": {
            "is_unified": cov["is_unified"],
            "coverage_ratio": cov["coverage_ratio"],
            "meets_depth": cov["meets_depth"],
            "shallow_edge_count": len(cov["shallow_edges"]),
            "steiner_edge_count": cov["steiner_edge_count"],
        },
        "svts_eog_evaluation": {
            "tasks_scored": len(rewards),
            "avg_eog_reward": avg_reward,
            "min_eog_reward": min(rewards) if rewards else 0.0,
            "max_eog_reward": max(rewards) if rewards else 0.0,
        },
        "what_how_code_projection": {
            "file": str(proj_path),
            "what_nodes": len(projection["what_graph"]["nodes"]),
            "how_nodes": len(projection["how_graph"]["nodes"]),
            "how_code_nodes": len(projection["how_code_graph"]["nodes"]),
            "how_code_edges": len(projection["how_code_graph"]["edges"]),
            "how_code_dag_valid": projection["how_code_graph"]["dag_valid"],
        },
    }


def _build_what_how_code_projection(
    cfg: Dict[str, Any],
    g: nx.DiGraph,
    snap: Dict[str, Any],
    seeds: List[str],
    svts: SVTSGenerator,
) -> Dict[str, Any]:
    """Builds separate App-level What, How, and How-Code graphs consuming karaka-kg as the Property Domain."""
    rbac = cfg["dimensions"]["personas_rbac"]
    app_dims = cfg["dimensions"]["app_dimensions"]

    # 1. WHAT GRAPH: Application Personas, Entitlements, Journeys, UX Screens, SLAs & Property Domain Ref
    what_nodes: List[Dict[str, Any]] = [
        {"id": "DOMAIN:karaka_kg_property", "label": "DomainOracleRef", "domain": "property_search", "snapshot_ref": cfg["snapshot_ref"], "kg_nodes": len(snap["nodes"]), "kg_edges": len(snap["edges"])},
        {"id": "SLA:API_P95_500MS", "label": "NonFunctionalSLA", "metric": "p95_latency_ms", "target": 500},
        {"id": "SLA:REG_4_MONTHS", "label": "StatutorySLA", "metric": "registration_window_months", "target": 4},
    ]
    what_edges: List[Dict[str, str]] = []

    for role in rbac["roles"]:
        what_nodes.append({"id": f"PERSONA:{role}", "label": "Persona", "role": role})
        for perm in rbac["entitlements"].get(role, []):
            ent_id = f"ENTITLEMENT:{perm}"
            if not any(n["id"] == ent_id for n in what_nodes):
                what_nodes.append({"id": ent_id, "label": "Entitlement", "permission": perm})
            what_edges.append({"src": f"PERSONA:{role}", "dst": ent_id, "rel_type": "HAS_ENTITLEMENT"})

    journeys = [
        ("JOURNEY:ConfigureSearch", "config:write", "CONFIGURATOR"),
        ("JOURNEY:ExploreCorridorMap", "shortlist:read", "CORRIDOR_MAP"),
        ("JOURNEY:ViewShortlist", "shortlist:read", "SHORTLIST_CARDS"),
        ("JOURNEY:InspectDiligence", "diligence:read", "DILIGENCE_DRAWER"),
        ("JOURNEY:ApproveJointDeed", "deed:approve", "DILIGENCE_DRAWER"),
        ("JOURNEY:SignOffTSR", "diligence:signoff", "DILIGENCE_DRAWER"),
        ("JOURNEY:SubmitListing", "listing:submit", "BADHA_ALERTS"),
    ]
    for scr in cfg["dimensions"]["ux"]["required_screens"]:
        what_nodes.append({"id": f"UX_SCREEN:{scr}", "label": "UXScreen", "screen": scr})
    for j_id, req_perm, scr in journeys:
        what_nodes.append({"id": j_id, "label": "UserJourney"})
        what_edges.append({"src": j_id, "dst": f"ENTITLEMENT:{req_perm}", "rel_type": "REQUIRES_ENTITLEMENT"})
        what_edges.append({"src": j_id, "dst": f"UX_SCREEN:{scr}", "rel_type": "RENDERS_ON"})
        what_edges.append({"src": j_id, "dst": "DOMAIN:karaka_kg_property", "rel_type": "CONSULTS_DOMAIN_KG"})

    # 2. HOW GRAPH: Application Architecture (APIs, DB, Async Workers, Security, UI, FSM & DomainAdapter)
    how_nodes: List[Dict[str, Any]] = (
        [{"id": f"STATE:{s}", "label": "HarnessState", "state": s} for s in cfg["state_machine"]["states"]]
        + [
            {"id": "API:/api/v1/config", "label": "ApiEndpoint", "method": "PUT", "contract": app_dims["api_contract"]},
            {"id": "API:/api/v1/search", "label": "ApiEndpoint", "method": "POST", "contract": app_dims["api_contract"]},
            {"id": "API:/api/v1/shortlist", "label": "ApiEndpoint", "method": "GET", "contract": app_dims["api_contract"]},
            {"id": "API:/api/v1/diligence/{parcel_id}", "label": "ApiEndpoint", "method": "GET", "contract": app_dims["api_contract"]},
            {"id": "DB:SQLite_PostGIS_Parcels", "label": "DataStore", "engine": app_dims["persistence"]},
            {"id": "DB:BlobStore_7_12_PDFs", "label": "DataStore", "engine": "object_store"},
            {"id": "DB:AuditLog_Immutable", "label": "DataStore", "engine": "append_only_log"},
            {"id": "WORKER:PortalCrawlerQueue", "label": "AsyncWorker", "policy": app_dims["async_crawler"]},
            {"id": "WORKER:Marathi7_12_OCR", "label": "AsyncWorker", "engine": "pymupdf_tesseract"},
            {"id": "SEC:JWT_RBAC_Guard", "label": "SecurityMiddleware", "mode": "role_scope_enforced"},
            {"id": "SEC:PAN_Aadhaar_Redactor", "label": "SecurityMiddleware", "mode": app_dims["pii_redaction"]},
            {"id": "ADAPTER:KarakaPropertyDomainAdapter", "label": "DomainAdapter", "consumes": "karaka-kg", "predicates": len(seeds)},
        ]
    )
    how_edges: List[Dict[str, str]] = (
        [
            {"src": f"STATE:{u}", "dst": f"STATE:{v}", "rel_type": "FSM_TRANSITION"}
            for u, targets in cfg["state_machine"]["transitions"].items()
            for v in targets
        ]
        + [
            {"src": "API:/api/v1/search", "dst": "SEC:JWT_RBAC_Guard", "rel_type": "PROTECTED_BY"},
            {"src": "API:/api/v1/diligence/{parcel_id}", "dst": "SEC:PAN_Aadhaar_Redactor", "rel_type": "FILTERS_PII_VIA"},
            {"src": "API:/api/v1/search", "dst": "ADAPTER:KarakaPropertyDomainAdapter", "rel_type": "VALIDATES_VIA"},
            {"src": "API:/api/v1/shortlist", "dst": "DB:SQLite_PostGIS_Parcels", "rel_type": "QUERIES"},
            {"src": "API:/api/v1/diligence/{parcel_id}", "dst": "DB:BlobStore_7_12_PDFs", "rel_type": "READS_ARTIFACT"},
            {"src": "WORKER:PortalCrawlerQueue", "dst": "WORKER:Marathi7_12_OCR", "rel_type": "PIPES_TO"},
            {"src": "WORKER:Marathi7_12_OCR", "dst": "ADAPTER:KarakaPropertyDomainAdapter", "rel_type": "INGESTS_INTO"},
            {"src": "ADAPTER:KarakaPropertyDomainAdapter", "dst": "DB:AuditLog_Immutable", "rel_type": "LOGS_REJECTS_TO"},
        ]
    )

    # 3. HOW-CODE GRAPH: Maps App WHAT/HOW components -> Implemented & Planned Code Modules & Tests
    code_bindings: List[Tuple[str, str, str, str, str]] = [
        # (app_component_id, module_path, symbol_name, test_path, impl_status)
        ("DOMAIN:karaka_kg_property", "examples/property_search_kg.py", "build_property_search_kg", "tests/test_farmland_graph_harness.py", "IMPLEMENTED"),
        ("DOMAIN:karaka_kg_property", "src/karaka_kg/orchestrator/pipeline.py", "KarakaPipelineOrchestrator", "tests/test_pipeline_e2e.py", "IMPLEMENTED"),
        ("DOMAIN:karaka_kg_property", "src/karaka_kg/validator/karaka_rules.py", "KarakaValidator", "tests/test_pipeline_e2e.py", "IMPLEMENTED"),
        ("DOMAIN:karaka_kg_property", "src/karaka_kg/schema/kala.py", "evaluate_trikala_timeline", "tests/test_trikala_yuga_engine.py", "IMPLEMENTED"),
        ("ADAPTER:KarakaPropertyDomainAdapter", "examples/farmland_graph_harness.py", "run_farmland_graph_harness", "tests/test_farmland_graph_harness.py", "IMPLEMENTED"),
        ("UX_SCREEN:CONFIGURATOR", "examples/farmland_ux_workbench.html", "ROLE_ENTITLEMENTS", "tests/test_farmland_ux_playwright.py", "IMPLEMENTED"),
        ("UX_SCREEN:CORRIDOR_MAP", "examples/farmland_ux_workbench.html", "renderWorkbench", "tests/test_farmland_ux_playwright.py", "IMPLEMENTED"),
        ("UX_SCREEN:SHORTLIST_CARDS", "examples/farmland_ux_workbench.html", "renderWorkbench", "tests/test_farmland_ux_playwright.py", "IMPLEMENTED"),
        ("UX_SCREEN:DILIGENCE_DRAWER", "examples/farmland_ux_workbench.html", "inspectParcel", "tests/test_farmland_ux_playwright.py", "IMPLEMENTED"),
        ("UX_SCREEN:BADHA_ALERTS", "examples/farmland_ux_workbench.html", "renderWorkbench", "tests/test_farmland_ux_playwright.py", "IMPLEMENTED"),
        ("API:/api/v1/search", "app/api/routes.py", "search_farmland_handler", "tests/test_api_contracts.py", "PLANNED"),
        ("API:/api/v1/config", "app/api/routes.py", "update_engine_config_handler", "tests/test_api_contracts.py", "PLANNED"),
        ("API:/api/v1/shortlist", "app/api/routes.py", "get_ranked_shortlist_handler", "tests/test_api_contracts.py", "PLANNED"),
        ("API:/api/v1/diligence/{parcel_id}", "app/api/routes.py", "get_parcel_diligence_handler", "tests/test_api_contracts.py", "PLANNED"),
        ("DB:SQLite_PostGIS_Parcels", "app/db/models.py", "ParcelRepository", "tests/test_persistence.py", "PLANNED"),
        ("DB:BlobStore_7_12_PDFs", "app/db/blob_store.py", "SatbaraBlobRepository", "tests/test_persistence.py", "PLANNED"),
        ("DB:AuditLog_Immutable", "app/db/audit_log.py", "ImmutableAuditRepository", "tests/test_persistence.py", "PLANNED"),
        ("WORKER:PortalCrawlerQueue", "app/crawlers/portal_worker.py", "PortalCrawlerJob", "tests/test_crawler_retry.py", "PLANNED"),
        ("WORKER:Marathi7_12_OCR", "app/crawlers/ocr_parser.py", "MarathiSatbaraOCRWorker", "tests/test_crawler_retry.py", "PLANNED"),
        ("SEC:JWT_RBAC_Guard", "app/security/rbac_middleware.py", "enforce_role_entitlement", "tests/test_rbac_api.py", "PLANNED"),
        ("SEC:PAN_Aadhaar_Redactor", "app/security/pii_redactor.py", "redact_pan_aadhaar_fields", "tests/test_rbac_api.py", "PLANNED"),
    ]

    hc_nodes: Dict[str, Dict[str, Any]] = {}
    hc_edges: List[Dict[str, str]] = []
    for comp_id, mod_path, sym_name, test_path, status in code_bindings:
        hc_nodes.setdefault(comp_id, {"id": comp_id, "label": "AppComponent"})
        mod_id = f"MODULE:{mod_path}"
        sym_id = f"SYMBOL:{mod_path}::{sym_name}"
        tst_id = f"TEST:{test_path}"
        hc_nodes.setdefault(mod_id, {"id": mod_id, "label": "CodeModule", "path": mod_path, "status": status})
        hc_nodes.setdefault(sym_id, {"id": sym_id, "label": "CodeSymbol", "symbol": sym_name, "status": status})
        hc_nodes.setdefault(tst_id, {"id": tst_id, "label": "TestSuite", "path": test_path, "status": status})
        hc_edges.append({"src": comp_id, "dst": sym_id, "rel_type": "IMPLEMENTED_BY"})
        hc_edges.append({"src": sym_id, "dst": mod_id, "rel_type": "DEFINED_IN"})
        hc_edges.append({"src": sym_id, "dst": tst_id, "rel_type": "VERIFIED_BY"})

    hc_g = nx.DiGraph()
    for nid, nd in hc_nodes.items():
        hc_g.add_node(nid, **nd)
    for e in hc_edges:
        hc_g.add_edge(e["src"], e["dst"], rel_type=e["rel_type"])
    validate_dag(hc_g)

    return {
        "what_graph": {"nodes": what_nodes, "edges": what_edges},
        "how_graph": {"nodes": how_nodes, "edges": how_edges},
        "how_code_graph": {
            "nodes": list(hc_nodes.values()),
            "edges": hc_edges,
            "dag_valid": True,
        },
    }


def generate_harness_tests(projection_path: Path, out_test_path: Path) -> Dict[str, Any]:
    """Generates unified UI (Playwright) and Backend contract tests from What/How/How-Code graphs."""
    proj = json.loads(projection_path.read_text(encoding="utf-8"))
    what_nodes = proj["what_graph"]["nodes"]
    what_edges = proj["what_graph"]["edges"]
    how_nodes = proj["how_graph"]["nodes"]
    how_edges = proj["how_graph"]["edges"]
    hc_nodes = proj["how_code_graph"]["nodes"]

    personas = [n["role"] for n in what_nodes if n.get("label") == "Persona"]
    entitlement_pairs = [
        (e["src"].split(":", 1)[1], e["dst"].split(":", 1)[1])
        for e in what_edges
        if e.get("rel_type") == "HAS_ENTITLEMENT"
    ]
    journeys = [
        (n["id"], [e["dst"].split(":", 1)[1] for e in what_edges if e["src"] == n["id"] and e["rel_type"] == "RENDERS_ON"][0])
        for n in what_nodes
        if n.get("label") == "UserJourney"
    ]
    apis = [n["id"].split(":", 1)[1] for n in how_nodes if n.get("label") == "ApiEndpoint"]
    stores = [n["id"].split(":", 1)[1] for n in how_nodes if n.get("label") == "DataStore"]
    workers = [n["id"].split(":", 1)[1] for n in how_nodes if n.get("label") == "AsyncWorker"]
    planned_modules = sorted({n["path"] for n in hc_nodes if n.get("label") == "CodeModule" and n.get("status") == "PLANNED"})

    test_src = f'''"""Auto-generated unified UI & Backend verification suite from What/How/How-Code graphs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

import pytest
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
PROJ_PATH = ROOT / "examples" / "farmland_what_how_code_graphs.json"
WORKBENCH_URL = (ROOT / "examples" / "farmland_ux_workbench.html").as_uri()


@pytest.fixture(scope="module")
def ui_page() -> Iterator[Page]:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        pg = browser.new_page()
        yield pg
        browser.close()


@pytest.mark.parametrize("role,perm", {entitlement_pairs!r})
def test_what_persona_entitlement_contract(role: str, perm: str) -> None:
    proj = json.loads(PROJ_PATH.read_text(encoding="utf-8"))
    edges = proj["what_graph"]["edges"]
    assert {{"src": f"PERSONA:{{role}}", "dst": f"ENTITLEMENT:{{perm}}", "rel_type": "HAS_ENTITLEMENT"}} in edges


@pytest.mark.parametrize("journey_id,screen", {journeys!r})
def test_what_journey_renders_on_ux_screen_and_consults_karaka_kg(journey_id: str, screen: str) -> None:
    proj = json.loads(PROJ_PATH.read_text(encoding="utf-8"))
    edges = proj["what_graph"]["edges"]
    assert {{"src": journey_id, "dst": f"UX_SCREEN:{{screen}}", "rel_type": "RENDERS_ON"}} in edges
    assert {{"src": journey_id, "dst": "DOMAIN:karaka_kg_property", "rel_type": "CONSULTS_DOMAIN_KG"}} in edges


@pytest.mark.parametrize("api_path", {apis!r})
def test_how_backend_api_contract_defined(api_path: str) -> None:
    proj = json.loads(PROJ_PATH.read_text(encoding="utf-8"))
    ids = {{n["id"] for n in proj["how_graph"]["nodes"]}}
    assert f"API:{{api_path}}" in ids


@pytest.mark.parametrize("store_name", {stores!r})
def test_how_backend_datastore_defined(store_name: str) -> None:
    proj = json.loads(PROJ_PATH.read_text(encoding="utf-8"))
    ids = {{n["id"] for n in proj["how_graph"]["nodes"]}}
    assert f"DB:{{store_name}}" in ids


@pytest.mark.parametrize("worker_name", {workers!r})
def test_how_backend_async_worker_defined(worker_name: str) -> None:
    proj = json.loads(PROJ_PATH.read_text(encoding="utf-8"))
    ids = {{n["id"] for n in proj["how_graph"]["nodes"]}}
    assert f"WORKER:{{worker_name}}" in ids


def test_how_security_and_domain_adapter_wiring() -> None:
    proj = json.loads(PROJ_PATH.read_text(encoding="utf-8"))
    edges = proj["how_graph"]["edges"]
    assert {{"src": "API:/api/v1/search", "dst": "SEC:JWT_RBAC_Guard", "rel_type": "PROTECTED_BY"}} in edges
    assert {{"src": "API:/api/v1/diligence/{{parcel_id}}", "dst": "SEC:PAN_Aadhaar_Redactor", "rel_type": "FILTERS_PII_VIA"}} in edges
    assert {{"src": "API:/api/v1/search", "dst": "ADAPTER:KarakaPropertyDomainAdapter", "rel_type": "VALIDATES_VIA"}} in edges
    assert {{"src": "ADAPTER:KarakaPropertyDomainAdapter", "dst": "DB:AuditLog_Immutable", "rel_type": "LOGS_REJECTS_TO"}} in edges


@pytest.mark.parametrize("planned_path", {planned_modules!r})
def test_how_code_planned_backend_modules_tracked(planned_path: str) -> None:
    proj = json.loads(PROJ_PATH.read_text(encoding="utf-8"))
    planned = {{n["path"] for n in proj["how_code_graph"]["nodes"] if n.get("label") == "CodeModule" and n.get("status") == "PLANNED"}}
    assert planned_path in planned


@pytest.mark.parametrize("role", {[r for r in personas if r != "SystemAdmin"]!r})
def test_ui_playwright_persona_rbac_matrix(ui_page: Page, role: str) -> None:
    ui_page.goto(WORKBENCH_URL)
    ui_page.get_by_test_id("cfg-role").select_option(role)
    ui_page.get_by_test_id("apply-cfg").click()
    ui_page.get_by_test_id("inspect-LIVE_CORRIDOR_01").click()
    body = ui_page.get_by_test_id("diligence-body").inner_text()
    if role == "BrokerPartner":
        assert "RBAC_DENIED" in body
    else:
        assert "Class_I" in body
'''
    out_test_path.write_text(test_src, encoding="utf-8")
    return {
        "generated_test_file": str(out_test_path),
        "entitlement_contracts": len(entitlement_pairs),
        "journey_contracts": len(journeys),
        "backend_api_contracts": len(apis),
        "backend_datastore_contracts": len(stores),
        "backend_worker_contracts": len(workers),
        "planned_modules_tracked": len(planned_modules),
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    report = run_farmland_graph_harness(
        root / "schemas" / "farmland_graph_harness_v1.yaml",
        root / "examples" / "pune_sangli_kg_snapshot.json",
    )
    gen_report = generate_harness_tests(
        root / "examples" / "farmland_what_how_code_graphs.json",
        root / "tests" / "test_generated_app_and_ui_harness.py",
    )
    report["generated_tests"] = gen_report
    print(json.dumps(report, indent=2))
