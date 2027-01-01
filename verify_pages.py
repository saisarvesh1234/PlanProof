"""Check the static PlanProof prototype in Chrome. Pass --live to check GitHub Pages."""

import argparse
import functools
import http.server
import json
import threading
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import sync_playwright

LIVE = "https://saisarvesh1234.github.io/PlanProof/"


@contextmanager
def site(live):
    if live:
        yield LIVE
        return
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler,
        directory=str(Path(__file__).parent / "docs"),
    )
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            thread.join()


def check(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 920})
    page.set_default_timeout(30000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url)
    page.click("#next")
    assert "spending limit" in page.inner_text("#clarify")
    page.fill("#money", "7 lakh")
    page.click("#next")
    page.wait_for_selector("#command")

    def ask(s):
        page.fill("#command", s)
        page.press("#command", "Enter")

    def metrics(mean, spend, hits):
        text = page.inner_text("#studio")
        assert f"{mean:,}" in text and spend in text and f"{hits:,} of 1,500" in text
        assert "Mean views" in text and "Middle 80%" in text
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    metrics(6650991, "₹7,00,000", 1489)
    ask("Why not Hugo Flores? Is the price too high?")
    assert "₹55,000" in page.inner_text("#reply")
    for request in [
        "Don't replace the most expensive creator.",
        "I don’t like the most expensive creator. Do not replace them.",
        "Replace them.",
        "I don't like the most expensive creator. Replace them and raise the budget to 9 lakh.",
    ]:
        ask(request)
        assert not page.is_visible("#preview")
        metrics(6650991, "₹7,00,000", 1489)
    for request in [
        "Replace the most expensive creator without increasing my budget.",
        "I don’t like the most expensive creator. Replace them…",
        "I don't like the most expensive creator. Replace them without increasing my budget.",
    ]:
        ask(request)
        assert page.is_visible("#preview")
        reply = page.inner_text("#reply")
        assert "Neel Flint" in reply and "Fran Mills" in reply
        metrics(6650991, "₹7,00,000", 1489)
    page.click("#preview")
    metrics(6116719, "₹7,00,000", 1486)
    ask("Cut the budget to ₹6,00,000")
    metrics(5830258, "₹5,96,000", 1472)
    ask("Set budget to ₹6.5 lakh")
    metrics(6086884, "₹6,48,000", 1478)
    assert "Excluded Neel Flint" in page.inner_text("#studio")
    page.click("#approve")
    with page.expect_download() as dl:
        page.get_by_text("Download record").click()
    record = json.loads(Path(dl.value.path()).read_bytes())
    assert record["budget"] == 650000 and record["views"] == 6086884
    assert sum(row["amount"] for row in record["bookings"]) == 648000
    assert all(row["name"] != "Neel Flint" for row in record["bookings"])
    page.click("#reset")
    page.fill("#goal", "Gaming headset for ₹6.5 lakh. Target 1 million views.")
    page.click("#next")
    page.click("#next")
    page.wait_for_selector("#command")
    metrics(6207303, "₹6,48,000", 1480)
    page.click("#reset")
    page.fill(
        "#goal",
        "Launch an affordable smartwatch for college students aged 18-25. Budget ₹6.5 lakh, target 1 million views. Prefer trustworthy creators.",
    )
    page.click("#next")
    assert "gadgets" in page.inner_text("#chips")
    assert page.is_checked("#safety")
    assert page.input_value("#money") == "₹6,50,000"
    page.click("#next")
    page.wait_for_selector("#command")
    assert "Conservative" in page.inner_text("#studio")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    ask("Who is the riskiest creator?")
    assert "Highest review" in page.inner_text("#reply")
    ask("How much do they charge?")
    assert "per post" in page.inner_text("#reply")
    ask("What if they fail?")
    assert "misses every post" in page.inner_text("#reply")
    ask("How about ₹6 lakh?")
    assert page.is_visible("#preview")
    assert "₹6,50,000 limit" in page.inner_text(".metrics")
    page.click("#preview")
    assert "₹6,00,000 limit" in page.inner_text(".metrics")
    ask("What changed?")
    assert "Spend moved" in page.inner_text("#reply")
    ask("Undo")
    assert "₹6,50,000 limit" in page.inner_text(".metrics")
    ask("Cut it by 10%")
    assert "₹5,85,000 limit" in page.inner_text(".metrics")
    ask("Set the target to 2 million views")
    assert "2,000,000 target" in page.inner_text(".metrics")
    ask("How much is left?")
    assert "left" in page.inner_text("#reply")
    page.click("#reset")
    page.fill("#goal", "Launch a smartwatch with 6 or 7 lakh")
    page.click("#next")
    assert "one budget" in page.inner_text("#notice")
    page.fill("#goal", "Launch a Flimble for five lakh. Avoid banned claims.")
    page.click("#next")
    assert "Which topic" in page.inner_text("#filters")
    page.select_option("#add-topic", "travel")
    assert "banned claims" in page.inner_text("#unsupported")
    page.click("#next")
    assert "manual review" in page.inner_text("#notice")
    page.check("#review")
    page.click("#next")
    page.wait_for_selector("#command")
    assert "travel" in page.inner_text("#studio")
    assert not errors, errors
    page.close()
    print("Passed", url, width)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    with site(parser.parse_args().live) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        try:
            for width in [1320, 390]:
                check(browser, url, width)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
