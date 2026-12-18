"""Playwright component tests for REQ_09_A..REQ_09_E on the Farmland UX Workbench."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest
from playwright.sync_api import Page, sync_playwright

WORKBENCH_URL = (Path(__file__).resolve().parent.parent / "examples" / "farmland_ux_workbench.html").as_uri()


@pytest.fixture(scope="module")
def page() -> Iterator[Page]:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        pg = browser.new_page()
        yield pg
        browser.close()


def test_req_09_a_and_b_configurator_and_corridor_map(page: Page) -> None:
    page.goto(WORKBENCH_URL)
    assert page.get_by_test_id("configurator-panel").get_attribute("data-req") == "REQ_09_A"
    assert page.get_by_test_id("corridor-map").get_attribute("data-req") == "REQ_09_B"

    pins = page.get_by_test_id("map-pins").inner_text()
    assert "Walwa (6 km off NH48)" in pins
    assert "Palus (11 km off NH48)" in pins

    page.get_by_test_id("cfg-detour").fill("8")
    page.get_by_test_id("apply-cfg").click()
    pins_after = page.get_by_test_id("map-pins").inner_text()
    assert "Walwa (6 km off NH48)" in pins_after
    assert "Palus (11 km off NH48)" not in pins_after


def test_req_09_c_shortlist_cards_and_budget_filter(page: Page) -> None:
    page.goto(WORKBENCH_URL)
    assert page.get_by_test_id("shortlist-panel").get_attribute("data-req") == "REQ_09_C"
    assert page.get_by_test_id("parcel-card-LIVE_CORRIDOR_01").is_visible()
    assert page.get_by_test_id("parcel-card-LIVE_CORRIDOR_02").is_visible()

    page.get_by_test_id("cfg-budget").fill("42")
    page.get_by_test_id("apply-cfg").click()
    assert page.get_by_test_id("parcel-card-LIVE_CORRIDOR_01").count() == 0
    assert page.get_by_test_id("parcel-card-LIVE_CORRIDOR_02").is_visible()


def test_req_09_d_diligence_drawer_7_12_and_ferfar(page: Page) -> None:
    page.goto(WORKBENCH_URL)
    assert page.get_by_test_id("diligence-drawer").get_attribute("data-req") == "REQ_09_D"
    page.get_by_test_id("inspect-LIVE_CORRIDOR_01").click()
    body = page.get_by_test_id("diligence-body").inner_text()
    assert "LIVE_CORRIDOR_01" in body
    assert "Class_I" in body
    assert "NIL" in body
    assert "Clear 30-Yr Chain" in body


def test_req_09_e_badha_fragmentation_and_fema_nri_veto(page: Page) -> None:
    page.goto(WORKBENCH_URL)
    assert page.get_by_test_id("badha-banner").get_attribute("data-req") == "REQ_09_E"
    alerts = page.get_by_test_id("badha-list").inner_text()
    assert "BADHA_FRAGMENTATION (VETO_FRAG_03)" in alerts

    page.get_by_test_id("cfg-citizenship").select_option("NRI")
    page.get_by_test_id("apply-cfg").click()
    alerts_nri = page.get_by_test_id("badha-list").inner_text()
    assert "ERR_FEMA_NRI_R" in alerts_nri
    assert page.get_by_test_id("parcel-card-LIVE_CORRIDOR_01").count() == 0


def test_req_10_rbac_persona_entitlement_enforcement(page: Page) -> None:
    page.goto(WORKBENCH_URL)
    page.get_by_test_id("cfg-role").select_option("BrokerPartner")
    page.get_by_test_id("apply-cfg").click()
    assert "RBAC_RESTRICTED (BrokerPartner)" in page.get_by_test_id("badha-list").inner_text()

    page.get_by_test_id("inspect-LIVE_CORRIDOR_01").click()
    assert "RBAC_DENIED" in page.get_by_test_id("diligence-body").inner_text()

    page.get_by_test_id("cfg-role").select_option("LegalAdvocate")
    page.get_by_test_id("apply-cfg").click()
    page.get_by_test_id("inspect-LIVE_CORRIDOR_01").click()
    body = page.get_by_test_id("diligence-body").inner_text()
    assert "LegalAdvocate" in body
    assert "Class_I" in body
