"""Smoke-test the actual real-catalog Pages release. No TMDB token required."""
import sys
import json
from urllib.request import urlopen
from urllib.parse import urljoin
from playwright.sync_api import sync_playwright, expect
from browser_smoke import ready


def main(url):
    ready(url)
    with urlopen(urljoin(url, "catalog.json"), timeout=10) as response:
        data = json.load(response)
    assert data["source"] == "tmdb" and len(data["movies"]) >= 100
    assert all(m["id"] > 0 and m["source"] == "tmdb" for m in data["movies"])
    assert len(data["vectors"]) == len(data["movies"])
    assert any(m["poster_url"] for m in data["movies"])
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors, api_calls = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda req: api_calls.append(req.url) if "api.themoviedb.org" in req.url or "/api/" in req.url else None)
        page.goto(url)
        expect(page.get_by_text("Real TMDB movies", exact=False)).to_be_visible()
        expect(page.locator(".movie-card")).to_have_count(24)
        expect(page.get_by_role("button", name="Local viewer")).to_be_visible()
        page.locator(".movie-card").first.click()
        dialog = page.get_by_role("dialog")
        expect(dialog.locator("#movie-title")).to_be_visible()
        expect(dialog.locator(".match-label").first).to_be_visible()
        dialog.get_by_text("Why this recommendation?").first.click()
        expect(dialog.get_by_text("Share of this similarity score:", exact=False).first).to_be_visible()
        dialog.get_by_role("button", name="5 stars: Loved it").click()
        expect(dialog.get_by_role("button", name="5 stars: Loved it")).to_have_attribute("aria-pressed", "true")
        dialog.get_by_role("button", name="+ Watchlist").click()
        expect(dialog.get_by_role("button", name="✓ In your watchlist")).to_have_attribute("aria-pressed", "true")
        dialog.get_by_role("button", name="Close movie details").click()
        page.get_by_role("button", name="My library").click()
        expect(page.locator(".movie-card")).to_have_count(1)
        page.reload()
        expect(page.get_by_role("button", name="Local viewer")).to_be_visible()
        page.get_by_role("button", name="My library").click()
        expect(page.locator(".movie-card")).to_have_count(1)
        page.get_by_role("button", name="For you").click()
        expect(page.locator(".movie-card")).to_have_count(24)
        page.set_viewport_size({"width":390,"height":844})
        page.get_by_role("button", name="Discover", exact=True).click()
        expect(page.locator(".movie-card")).to_have_count(24)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Mobile width overflow"
        assert not errors, errors
        assert not api_calls, "Static catalog unexpectedly called a private API"
        browser.close()
    print(f"Verified real catalog ({len(data['movies'])} movies), evidence, stars, preferences, recommendations and mobile layout.")


if __name__ == "__main__":
    main(sys.argv[1])
