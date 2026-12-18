"""Auto-generated unified UI & Backend verification suite from What/How/How-Code graphs."""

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


@pytest.mark.parametrize("role,perm", [('PrimaryBuyer', 'config:write'), ('PrimaryBuyer', 'shortlist:read'), ('PrimaryBuyer', 'diligence:read'), ('CoBuyerMother', 'shortlist:read'), ('CoBuyerMother', 'deed:approve'), ('CoBuyerMother', 'diligence:read'), ('LegalAdvocate', 'diligence:read'), ('LegalAdvocate', 'diligence:signoff'), ('BrokerPartner', 'listing:submit'), ('SystemAdmin', '*')])
def test_what_persona_entitlement_contract(role: str, perm: str) -> None:
    proj = json.loads(PROJ_PATH.read_text(encoding="utf-8"))
    edges = proj["what_graph"]["edges"]
    assert {"src": f"PERSONA:{role}", "dst": f"ENTITLEMENT:{perm}", "rel_type": "HAS_ENTITLEMENT"} in edges


@pytest.mark.parametrize("journey_id,screen", [('JOURNEY:ConfigureSearch', 'CONFIGURATOR'), ('JOURNEY:ExploreCorridorMap', 'CORRIDOR_MAP'), ('JOURNEY:ViewShortlist', 'SHORTLIST_CARDS'), ('JOURNEY:InspectDiligence', 'DILIGENCE_DRAWER'), ('JOURNEY:ApproveJointDeed', 'DILIGENCE_DRAWER'), ('JOURNEY:SignOffTSR', 'DILIGENCE_DRAWER'), ('JOURNEY:SubmitListing', 'BADHA_ALERTS')])
def test_what_journey_renders_on_ux_screen_and_consults_karaka_kg(journey_id: str, screen: str) -> None:
    proj = json.loads(PROJ_PATH.read_text(encoding="utf-8"))
    edges = proj["what_graph"]["edges"]
    assert {"src": journey_id, "dst": f"UX_SCREEN:{screen}", "rel_type": "RENDERS_ON"} in edges
    assert {"src": journey_id, "dst": "DOMAIN:karaka_kg_property", "rel_type": "CONSULTS_DOMAIN_KG"} in edges


@pytest.mark.parametrize("api_path", ['/api/v1/config', '/api/v1/search', '/api/v1/shortlist', '/api/v1/diligence/{parcel_id}'])
def test_how_backend_api_contract_defined(api_path: str) -> None:
    proj = json.loads(PROJ_PATH.read_text(encoding="utf-8"))
    ids = {n["id"] for n in proj["how_graph"]["nodes"]}
    assert f"API:{api_path}" in ids


@pytest.mark.parametrize("store_name", ['SQLite_PostGIS_Parcels', 'BlobStore_7_12_PDFs', 'AuditLog_Immutable'])
def test_how_backend_datastore_defined(store_name: str) -> None:
    proj = json.loads(PROJ_PATH.read_text(encoding="utf-8"))
    ids = {n["id"] for n in proj["how_graph"]["nodes"]}
    assert f"DB:{store_name}" in ids


@pytest.mark.parametrize("worker_name", ['PortalCrawlerQueue', 'Marathi7_12_OCR'])
def test_how_backend_async_worker_defined(worker_name: str) -> None:
    proj = json.loads(PROJ_PATH.read_text(encoding="utf-8"))
    ids = {n["id"] for n in proj["how_graph"]["nodes"]}
    assert f"WORKER:{worker_name}" in ids


def test_how_security_and_domain_adapter_wiring() -> None:
    proj = json.loads(PROJ_PATH.read_text(encoding="utf-8"))
    edges = proj["how_graph"]["edges"]
    assert {"src": "API:/api/v1/search", "dst": "SEC:JWT_RBAC_Guard", "rel_type": "PROTECTED_BY"} in edges
    assert {"src": "API:/api/v1/diligence/{parcel_id}", "dst": "SEC:PAN_Aadhaar_Redactor", "rel_type": "FILTERS_PII_VIA"} in edges
    assert {"src": "API:/api/v1/search", "dst": "ADAPTER:KarakaPropertyDomainAdapter", "rel_type": "VALIDATES_VIA"} in edges
    assert {"src": "ADAPTER:KarakaPropertyDomainAdapter", "dst": "DB:AuditLog_Immutable", "rel_type": "LOGS_REJECTS_TO"} in edges


@pytest.mark.parametrize("planned_path", ['app/api/routes.py', 'app/crawlers/ocr_parser.py', 'app/crawlers/portal_worker.py', 'app/db/audit_log.py', 'app/db/blob_store.py', 'app/db/models.py', 'app/security/pii_redactor.py', 'app/security/rbac_middleware.py'])
def test_how_code_planned_backend_modules_tracked(planned_path: str) -> None:
    proj = json.loads(PROJ_PATH.read_text(encoding="utf-8"))
    planned = {n["path"] for n in proj["how_code_graph"]["nodes"] if n.get("label") == "CodeModule" and n.get("status") == "PLANNED"}
    assert planned_path in planned


@pytest.mark.parametrize("role", ['PrimaryBuyer', 'CoBuyerMother', 'LegalAdvocate', 'BrokerPartner'])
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
