"""Exercise the actual built React app against a fixture-only server.

Run in CI with Playwright and Chromium installed. URLs are supplied explicitly;
never use this script against a live account or a user's private catalog.
"""
import argparse
from pathlib import Path
import re
import time
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


def ready(url):
    for _ in range(45):
        try:
            with urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return
        except OSError:
            pass
        time.sleep(1)
    raise RuntimeError(f"Server not ready: {url}")


def exercise(browser, url, demo, output):
    context = browser.new_context(viewport={"width": 1440, "height": 1000})
    page = context.new_page()
    page.set_default_timeout(15000)
    errors, api_calls = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: api_calls.append(request.url) if "/api/" in request.url else None)
    page.goto(url)
    expect(page.get_by_text("Fictional demo catalog.", exact=False)).to_be_visible()
    expect(page.locator(".movie-card")).to_have_count(6)
    title = page.get_by_role("button", name="View The Last Signal")
    expect(title).to_be_visible()
    prefix = "demo" if demo else "full"
    page.screenshot(path=output / f"{prefix}-desktop.png", full_page=True)

    if not demo:
        page.get_by_role("button", name="Sign in", exact=True).click()
        page.get_by_label("Username").fill("smokeuser")
        page.get_by_label("Password", exact=True).fill("fixture-password-123")
        page.get_by_role("button", name="Create account").click()
        expect(page.get_by_role("button", name="smokeuser")).to_be_visible()
    else:
        expect(page.get_by_role("button", name="Local viewer")).to_be_visible()

    # Deliberately block the external model download. The worker must fall
    # back rather than leave search permanently busy; keyword results survive.
    context.route("https://cdn.jsdelivr.net/**",lambda route:route.abort())
    page.locator("#meaning-query").fill("The Last Signal")
    page.locator(".meaning-form button[type=submit]").click()
    expect(page.get_by_text("AI model unavailable; keyword matches only.",exact=False)).to_be_visible(timeout=17000)
    expect(page.locator(".movie-card").first).to_have_attribute("aria-label","View The Last Signal")
    page.get_by_role("button",name="Start over",exact=True).click()
    page.get_by_role("combobox", name="Retrieval method").select_option("lexical")
    page.locator("#meaning-query").fill("The Last Singal")
    page.locator(".meaning-form button[type=submit]").click()
    expect(page.get_by_text("Did you mean?", exact=False)).to_be_visible()
    page.get_by_role("button", name="The Last Signal", exact=True).click()
    expect(page.locator(".discovery-turn strong").last).to_have_text("The Last Signal")
    expect(page.locator(".movie-card").first).to_have_attribute("aria-label", "View The Last Signal")
    page.locator("#meaning-query").fill("why first")
    page.locator(".meaning-form button[type=submit]").click()
    expect(page.get_by_text("Catalog synopsis:", exact=False)).to_be_visible()
    expect(page.locator(".movie-card")).to_have_count(1)
    page.get_by_role("button", name="Start over", exact=True).click()
    page.locator("#meaning-query").fill("year: 2023")
    page.locator(".meaning-form button[type=submit]").click()
    expect(page.get_by_text("Released 2023", exact=False)).to_be_visible()
    expect(page.locator(".movie-card")).to_have_count(1)
    expect(page.locator(".movie-card").first).to_have_attribute("aria-label", "View Beyond the Dunes")
    page.get_by_role("button", name="Start over", exact=True).click()

    page.get_by_role("searchbox").fill("The Last Signal")
    page.get_by_role("button", name="Explore", exact=True).click()
    expect(page.locator(".movie-card")).to_have_count(1)
    title.click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_role("heading", name="The Last Signal")).to_be_visible()
    expect(dialog.get_by_role("heading", name="Catalog connections")).to_be_visible()
    expect(dialog.locator(".match-label").first).to_have_text(re.compile(r"^\d+% similarity$"))
    dialog.get_by_text("Why this recommendation?").first.click()
    expect(dialog.get_by_text("Share of this similarity score:", exact=False).first).to_be_visible()
    stars = dialog.get_by_role("button", name="4.5 stars", exact=True)
    stars.click()
    expect(stars).to_have_attribute("aria-pressed", "true")
    seen=dialog.get_by_role("button",name="Seen this film",exact=True)
    seen.click()
    expect(dialog.get_by_role("button",name=re.compile("Seen this film"))).to_have_attribute("aria-pressed","true")
    if not demo:
        expect(dialog.get_by_text("4.50 / 5",exact=True)).to_be_visible()
    dialog.get_by_role("button", name="+ Watchlist").click()
    expect(dialog.get_by_role("button", name=re.compile("In your watchlist"))).to_have_attribute("aria-pressed", "true")
    page.screenshot(path=output / f"{prefix}-details.png")
    dialog.get_by_role("button", name="Close movie details").click()
    page.get_by_role("button", name="Watched", exact=True).click()
    expect(title).to_be_visible()
    page.reload()
    expect(page.get_by_role("button", name="Local viewer" if demo else "smokeuser")).to_be_visible()
    page.get_by_role("button", name="Watched",exact=True).click()
    expect(title).to_be_visible()
    page.get_by_role("button", name="For you").click()
    expect(page.get_by_role("heading", name="Recommended for you")).to_be_visible()
    expect(page.locator(".movie-card").first).to_be_visible()
    expect(title).to_have_count(0)
    if not demo:
        page.get_by_role("button", name="smokeuser").click()
        page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_role("button", name="Sign in", exact=True)).to_be_visible()

    page.set_viewport_size({"width": 390, "height": 844})
    page.get_by_role("button", name="Cinemind home").click()
    expect(page.locator(".movie-card").first).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Mobile page overflows horizontally"
    page.screenshot(path=output / f"{prefix}-mobile.png", full_page=True)
    page.locator(".movie-card").first.click()
    expect(page.get_by_role("dialog")).to_be_visible()
    assert page.get_by_role("dialog").evaluate("el => el.scrollWidth <= el.clientWidth + 1"), "Mobile dialog overflows"
    assert not errors, errors
    if demo:
        assert not api_calls, f"Static preview called an API: {api_calls}"
    context.close()
    print(f"{prefix}: catalog, search, details, evidence, stars, persistence, recommendations, mobile layout passed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", required=True)
    parser.add_argument("--full", required=True)
    parser.add_argument("--output", type=Path, default=Path("build/screenshots"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    ready(args.demo)
    ready(args.full.rstrip("/") + "/api/health")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        exercise(browser, args.demo, True, args.output)
        exercise(browser, args.full, False, args.output)
        browser.close()


if __name__ == "__main__":
    main()
