"""Browser check of the Barcode app screen (Playwright, 390 px wide) against a local instance on :8069 with the data
of scripts/e2e/stock_barcode_data.py and login admin/admin. Screenshots go to /out.

    docker run --rm --network host -v "$PWD/out":/out -v "$PWD/scripts/e2e/stock_barcode.py":/run.py:ro \\
        mcr.microsoft.com/playwright/python:v1.58.0-noble sh -c "pip install -q playwright==1.58.0; python3 -I /run.py"
"""

import sys

from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:8069"
OUT = "/out"
errors = []


def manual(page, code):
    page.fill(".o_athera_bc_input", code)
    page.click(".o_athera_bc_ok")
    page.wait_for_timeout(600)


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{BASE}/web/login")
    page.fill("input[name=login]", "admin")
    page.fill("input[name=password]", "admin")
    page.click("button[type=submit]")
    page.wait_for_url("**/odoo**")
    page.goto(f"{BASE}/odoo/action-athera_stock_barcode.action_barcode_main")
    expect(page.locator(".o_athera_bc_type").first).to_be_visible(timeout=20000)
    page.screenshot(path=f"{OUT}/1_main.png")
    print("CHECK main menu types:", page.locator(".o_athera_bc_type").count())
    # open document by scanning the operation-type barcode, then the picking
    manual(page, "OP-WH-IN")
    expect(page.locator(".o_athera_bc_picking")).to_have_count(1)
    page.locator(".o_athera_bc_picking").click()
    expect(page.locator(".o_athera_bc_line").first).to_be_visible()
    # hardware scanner: keys typed fast on the body then Enter
    page.locator("body").click(position={"x": 5, "y": 300})
    page.keyboard.type("8991001000011", delay=5)
    page.keyboard.press("Enter")
    page.wait_for_timeout(800)
    manual(page, "8991001000011")
    manual(page, "8991001000011")
    line = page.locator(".o_athera_bc_line", has_text="Kopi Bubuk")
    expect(line.locator(".o_athera_bc_qty")).to_have_text("3 / 3")
    print("CHECK keyboard-wedge + manual scans: Kopi 3 / 3")
    manual(page, "NOPE-404")
    expect(page.locator(".o_athera_bc_message.alert-danger")).to_be_visible()
    print("CHECK unknown barcode -> red message")
    manual(page, "8991001000035")
    expect(page.locator(".o_athera_bc_message")).to_contain_text("lot")
    manual(page, "LOT-E2E-1")
    expect(page.locator(".o_athera_bc_line", has_text="Susu UHT").locator(".o_athera_bc_qty")).to_have_text("1 / 2")
    page.screenshot(path=f"{OUT}/2_picking.png")
    page.click(".o_athera_bc_validate")
    page.wait_for_timeout(2500)
    page.screenshot(path=f"{OUT}/3a_after_validate.png")
    expect(page.locator(".modal")).to_be_visible()
    page.screenshot(path=f"{OUT}/3_backorder.png")
    page.locator(".modal button[name=process]").click()
    expect(page.locator(".o_athera_bc_done_banner")).to_be_visible(timeout=15000)
    page.screenshot(path=f"{OUT}/4_done.png")
    print("CHECK validate -> backorder wizard -> done banner")
    # stock count
    page.locator(".o_athera_bc_back").click()
    page.locator(".o_athera_bc_count").click()
    manual(page, "LOC-RAK-A1")
    manual(page, "8991001000028")
    manual(page, "8991001000028")
    row = page.locator(".o_athera_bc_count_line", has_text="Gula Pasir")
    expect(row.locator(".o_athera_bc_counted")).to_have_text("2")
    page.screenshot(path=f"{OUT}/5_count.png")
    page.click(".o_athera_bc_apply")
    page.wait_for_timeout(1000)
    expect(page.locator(".o_athera_bc_message.alert-success")).to_be_visible()
    print("CHECK count 2 + apply")
    browser.close()
print("console errors:", errors)
sys.exit(1 if errors else 0)
