"""Optional local browser smoke test with installed Chrome."""

import sys

from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    public = "--public" in sys.argv
    browser = pw.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    page.goto("http://127.0.0.1:8502" if public else "http://127.0.0.1:8501")
    page.get_by_text("Build spending plan", exact=True).wait_for(timeout=90000)
    page.screenshot(path="runs/public-brief.png" if public else "runs/brief.png")
    page.get_by_text("Build spending plan", exact=True).click()
    page.get_by_text("Stress & repair", exact=True).wait_for(timeout=120000)
    page.get_by_text("Stress & repair", exact=True).click()
    page.wait_for_timeout(2000)
    page.screenshot(
        path="runs/public-stress.png" if public else "runs/stress.png", full_page=True
    )
    print(page.locator("body").inner_text()[:1000])
    if not public:
        assert "SYNTHETIC DEMO" in page.locator("body").inner_text()
        edit = page.get_by_placeholder("Cut the budget to ₹6,00,000")
        edit.fill("Cut the budget to ₹6,00,000")
        page.get_by_text("Apply or explain", exact=True).click()
        page.get_by_text("₹6,00,000", exact=True).first.wait_for(timeout=120000)
        page.get_by_text("Approve & export", exact=True).click()
        page.get_by_text("Approve this version", exact=True).click()
        page.get_by_text("Recorded", exact=False).first.wait_for()
        for name in ["Allocation", "Scenarios", "Report"]:
            with page.expect_download() as response:
                page.get_by_text("Download " + name, exact=True).click()
            result = response.value
            result.save_as("runs/" + result.suggested_filename)
            print(result.suggested_filename)
    page.close()
    browser.close()
