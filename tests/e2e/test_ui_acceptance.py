"""End-to-end Playwright browser acceptance tests against live running ForgeOT frontend & backend."""

from __future__ import annotations

import os
import pytest
from playwright.sync_api import sync_playwright

FRONTEND_URL = os.environ.get("FORGEOT_E2E_URL", "http://127.0.0.1:3000")


@pytest.mark.skipif(os.environ.get("FORGEOT_RUN_E2E") != "1", reason="Set FORGEOT_RUN_E2E=1 with live stack running")
def test_full_browser_user_journey() -> None:
    page_errors: list[str] = []
    console_errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)

        page.goto(FRONTEND_URL, wait_until="networkidle")

        # 1. Login as seeded administrator
        page.fill('input[type="email"]', "admin@forgeot.local")
        page.fill('input[type="password"]', "ForgeOT!Admin2026")
        page.click('button[type="submit"]')
        page.wait_for_selector("text=Engineering Command Center", timeout=15000)

        # 2. Navigate to Projects & Create Project + Requirement
        page.click("text=Projects")
        page.fill('input[placeholder*="Water Station"]', "E2E Water Works")
        page.click("text=Create Project")
        page.wait_for_selector("text=Created project E2E Water Works", timeout=10000)

        page.fill('input[placeholder="Requirement title"]', "Monitor Pump Pressure via Modbus TCP")
        page.click("text=Add Requirement")
        page.wait_for_selector("text=Monitor Pump Pressure via Modbus TCP", timeout=10000)

        # 3. Network Engineering Studio
        page.click("text=Network Engineering Studio")
        page.click("text=+ Create Segmented OT Topology")
        page.wait_for_selector("text=TOPOLOGY VALID", timeout=10000)

        # 4. Provision & Operate Virtual Factory
        page.click("text=Virtual Factory")
        page.click("text=+ Provision Scenario")
        page.wait_for_selector("text=Process Controls & Live Telemetry", timeout=15000)
        page.click("text=Step 1x")
        page.wait_for_selector("text=tank_level_pct", timeout=10000)

        # Inject Fault & Recover in UI
        page.click("text=Inject Fault")
        page.wait_for_selector("text=FAULT_OVERTEMPERATURE", timeout=10000)
        page.click("text=Recover All")
        page.wait_for_selector("text=cleared", timeout=10000)

        # 5. Modbus & RS-485 Workbench real read
        page.click("text=Modbus & RS-485 Workbench")
        page.click("text=Execute Modbus Request")
        page.wait_for_selector("text=SUCCESS", timeout=10000)

        # 6. Python Studio create & execute inside isolated Docker sandbox against live Virtual PLC
        page.click("text=Python Development Studio")
        page.click("text=+ New Workspace")
        page.wait_for_selector("text=Run Script", timeout=10000)
        page.click("text=Run Script")
        page.wait_for_selector("text=EXIT 0", timeout=25000)

        # 7. Linux Laboratory launch & real Ubuntu exec
        page.click("text=Linux Laboratory")
        page.click("text=+ Launch Ubuntu Container")
        page.wait_for_selector("text=Exec Command", timeout=20000)
        page.click("text=Exec Command")
        page.wait_for_selector("text=Linux", timeout=15000)
        page.click("text=Remove")
        page.wait_for_timeout(1000)

        # 8. Architecture Designer, Decomposition & Task Generation
        page.click("text=Architecture Designer")
        page.click("text=+ Create Diagram")
        page.wait_for_selector("text=Structurizr DSL", timeout=10000)

        page.click("text=Architecture-to-Dev Engine")
        page.click("text=Add Component")
        page.wait_for_selector("text=COMP-MODBUS-01", timeout=10000)
        page.click("text=Generate & Allocate Backlog")
        page.wait_for_selector("text=Generated 2 skill-allocated tasks", timeout=10000)

        # 9. Tasks & Traceability
        page.click("text=Task & Team Management")
        page.wait_for_selector("text=TSK-001", timeout=10000)

        # 10. AI Engineering Assistant
        page.click("text=AI Engineering Assistant")
        page.click("text=Ask ForgeOT Assistant")
        page.wait_for_selector("text=Generated PyModbus 3.16 Client", timeout=10000)

        # 11. Edge Gateway Registration
        page.click("text=Edge Gateway Management")
        page.click("text=+ Register Edge Gateway")
        page.wait_for_selector("text=Agent Registered:", timeout=10000)

        # 12. Verify Light/Dark Theme Switch & Command Center live counts
        page.click('button[title="Toggle theme"]')
        page.click("text=Engineering Command Center")
        page.click("text=Refresh Telemetry")
        page.locator("main").get_by_text("E2E Water Works").first.wait_for(state="visible", timeout=10000)

        browser.close()

    assert not page_errors, f"Uncaught browser page errors: {page_errors}"
    assert not console_errors, f"Browser console errors: {console_errors}"
