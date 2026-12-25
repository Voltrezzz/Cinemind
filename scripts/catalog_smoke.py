"""Smoke-test the actual real-catalog Pages release. No TMDB token required."""
import sys
import json
from math import isfinite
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
    ingestion = data["ingestion"]
    assert ingestion["method"] == "checkpointed-discovery-delta-v1" and ingestion["completed"] is True
    assert ingestion["generation"] >= 1 and 1 <= ingestion["pages"] <= 35
    assert ingestion["received"] >= len(data["movies"])
    assert ingestion["received"] == sum(ingestion[k] for k in ("inserted", "updated", "unchanged", "duplicates"))
    enriched = [m for m in data["movies"] if "details" in m]
    if "enrichment" in data:
        assert 0 < data["enrichment"]["covered"] == len(enriched) <= len(data["movies"])
        for movie in enriched:
            detail = movie["details"]
            assert set(detail) == {"runtime", "original_language", "cast", "directors", "keywords", "fetched_at"}
            for field in ("cast", "directors", "keywords"):
                assert all(set(entity) == {"id", "name"} and entity["id"] > 0 and entity["name"] for entity in detail[field])
    assert any(m["poster_url"] for m in data["movies"])
    model = data["collaborative"]
    catalog_ids = {m["id"] for m in data["movies"]}
    assert model["method"] == "item-colike-cosine-v1" and model["covered_movies"] > 0
    assert model["covered_movies"] == len(model["neighbors"]) <= model["mapped_movies"] <= len(catalog_ids)
    for seed, items in model["neighbors"].items():
        assert int(seed) in catalog_ids and 0 < len(items) <= 12
        assert all(item["movie_id"] in catalog_ids and item["movie_id"] != int(seed) and
                   item["co_likes"] >= 5 and 0 < item["score"] <= 1 for item in items)
        assert len({item["movie_id"] for item in items}) == len(items)
    with urlopen(urljoin(url, "movielens-license.txt"),timeout=10) as response:
        assert b"Usage License" in response.read()
    matrix = data["matrix"]
    assert matrix["method"] == "biased-mf-sgd-v1" and matrix["covered_movies"] > 24
    assert matrix["covered_movies"] == len(matrix["items"]) <= len(catalog_ids)
    assert matrix["file_sha256"] == model["file_sha256"]
    for mid, row in matrix["items"].items():
        assert int(mid) in catalog_ids and row["rating_count"] >= matrix["minimum_item_ratings"]
        assert set(row) == {"bias", "vector", "rating_count"}
        assert len(row["vector"]) == matrix["config"]["factors"] and all(isfinite(x) for x in row["vector"])
        assert isfinite(row["bias"])
    hybrid = data["hybrid"]
    assert hybrid["method"] == "validation-weighted-hybrid-v1" and hybrid["edge_limit"] == 64
    assert hybrid["file_sha256"] == matrix["file_sha256"] == model["file_sha256"]
    assert set(hybrid["weights"]) == {"content", "collaborative", "matrix", "popularity"}
    assert all(w > 0 for w in hybrid["weights"].values()) and abs(sum(hybrid["weights"].values()) - 1) < 1e-9
    assert hybrid["calibration"]["selected_weights"] == hybrid["weights"] and hybrid["calibration"]["queries"] > 0
    learned = data["learning_to_rank"]
    assert learned["method"] == "monotone-pairwise-ltr-v2" and learned["file_sha256"] == hybrid["file_sha256"]
    assert learned["features"] == ["content", "collaborative", "matrix", "popularity", "collaborative_supported", "matrix_supported"]
    assert len(learned["coefficients"]) == 6 and all(isfinite(w) for w in learned["coefficients"])
    assert all(w >= 0 for w in learned["coefficients"][:4])
    assert 0 < learned["training_queries"] <= hybrid["calibration"]["queries"] and learned["training_pairs"] > 0
    assert 0 <= learned["final_objective"] < learned["initial_objective"]
    assert model["hybrid_edge_limit"] == 64
    for seed, rows in model["hybrid_neighbors"].items():
        assert int(seed) in catalog_ids and 0 < len(rows) <= 64
        assert rows[:12] == model["neighbors"][seed]
        assert len({row["movie_id"] for row in rows}) == len(rows)
        assert all(row["movie_id"] in catalog_ids and row["movie_id"] != int(seed) and row["co_likes"] >= 5 and 0 < row["score"] <= 1 for row in rows)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors, api_calls = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda req: api_calls.append(req.url) if "api.themoviedb.org" in req.url or "/api/" in req.url else None)
        page.goto(url)
        expect(page.get_by_text("Real TMDB movies", exact=False)).to_be_visible()
        expect(page.locator(".movie-card")).to_have_count(24)
        navigation = page.get_by_role("navigation", name="Main navigation")
        expect(navigation.get_by_role("button", name="AI search", exact=True)).to_have_count(0)
        expect(page.locator(".hero-carousel .hero-indicators button")).to_have_count(6)
        expect(page.locator("#meaning-query")).to_be_visible()
        expect(page.get_by_role("button", name="Local viewer")).to_be_visible()
        page.get_by_role("button", name="For you").click()
        expect(page.locator("#meaning-query")).to_have_count(0)
        expect(page.locator(".hero-carousel")).to_have_count(0)
        expect(page.get_by_role("combobox", name="Recommendation method")).to_have_value("hybrid")
        expect(page.get_by_text("Popular films to start", exact=False)).to_be_visible()
        expect(page.locator(".movie-card")).to_have_count(24)
        page.get_by_role("combobox", name="Recommendation method").select_option("learned")
        expect(page.get_by_text("Popular films to start. Rate or save movies to activate the learned ranker.")).to_be_visible()
        expect(page.locator(".movie-card")).to_have_count(24)
        assert page.locator(".movie-card").first.inner_text().find(sorted(data["movies"], key=lambda m: (-m["vote_count"], m["id"]))[0]["title"]) != -1
        page.get_by_role("combobox", name="Recommendation method").select_option("hybrid")
        page.get_by_role("button", name="Discover", exact=True).click()
        expect(page.locator(".movie-card")).to_have_count(24)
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
        page.get_by_role("combobox", name="Recommendation method").select_option("matrix")
        expect(page.get_by_text("Rate at least two MovieLens-mapped films", exact=False)).to_be_visible()
        expect(page.locator(".movie-card")).to_have_count(0)
        page.get_by_role("combobox", name="Recommendation method").select_option("content")
        expect(page.locator(".movie-card")).to_have_count(24)
        page.set_viewport_size({"width":390,"height":844})
        page.get_by_role("button", name="Discover", exact=True).click()
        expect(page.locator(".movie-card")).to_have_count(24)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Mobile width overflow"
        initial = sorted(data["movies"], key=lambda m: (-m["vote_count"], m["id"]))[:24]
        seed_index = next(i for i, movie in enumerate(initial) if str(movie["id"]) in model["neighbors"])
        page.locator(".movie-card").nth(seed_index).click()
        dialog = page.get_by_role("dialog")
        expect(dialog.get_by_role("heading", name="Often liked together")).to_be_visible()
        audience = dialog.get_by_role("button", name="Audience match:", exact=False)
        expect(audience).to_have_count(min(6, len(model["neighbors"][str(initial[seed_index]["id"])])))
        expect(dialog.get_by_text("Dataset license")).to_be_visible()
        target_id = model["neighbors"][str(initial[seed_index]["id"])][0]["movie_id"]
        audience.first.click()
        expect(page.get_by_role("dialog").locator("#movie-title")).to_have_text(next(m["title"] for m in data["movies"] if m["id"] == target_id))
        page.get_by_role("button", name="Close movie details").click()
        indices = [i for i, movie in enumerate(initial) if str(movie["id"]) in matrix["items"]][:2]
        assert len(indices) == 2
        for i, rating_label in zip(indices, ("5 stars: Loved it", "2 stars: Below average")):
            page.locator(".movie-card").nth(i).click()
            dialog = page.get_by_role("dialog")
            expect(dialog.locator("#movie-title")).to_have_text(initial[i]["title"])
            dialog.get_by_role("button", name=rating_label).click()
            expect(dialog.get_by_role("button", name=rating_label)).to_have_attribute("aria-pressed", "true")
            dialog.get_by_role("button", name="Close movie details").click()
        page.get_by_role("button", name="For you").click()
        page.get_by_role("combobox", name="Recommendation method").select_option("matrix")
        expect(page.get_by_text("Learned taste from", exact=False)).to_be_visible()
        expect(page.locator(".movie-card")).to_have_count(24)
        expect(page.get_by_text("MovieLens dataset license and attribution")).to_be_visible()
        for i in indices:
            expect(page.get_by_role("button", name=f"View {initial[i]['title']}", exact=True)).to_have_count(0)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Matrix results mobile width overflow"
        page.get_by_role("combobox", name="Recommendation method").select_option("hybrid")
        expect(page.get_by_text("Hybrid recommendations use", exact=False)).to_be_visible()
        expect(page.locator(".movie-card")).to_have_count(24)
        expect(page.get_by_text("MovieLens dataset license and attribution")).to_be_visible()
        for i in indices:
            expect(page.get_by_role("button", name=f"View {initial[i]['title']}", exact=True)).to_have_count(0)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Hybrid results mobile width overflow"
        page.get_by_role("combobox", name="Recommendation method").select_option("learned")
        expect(page.get_by_text("Learning to rank orders films", exact=False)).to_be_visible()
        expect(page.locator(".movie-card")).to_have_count(24)
        expect(page.get_by_text("MovieLens dataset license and attribution")).to_be_visible()
        for i in indices:
            expect(page.get_by_role("button", name=f"View {initial[i]['title']}", exact=True)).to_have_count(0)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Learned ranking mobile width overflow"
        # Actual static catalog discovery with no model download dependency.
        navigation.get_by_role("button", name="Discover", exact=True).click()
        expect(page.locator("#meaning-query")).to_be_visible()
        from collections import Counter
        titles = Counter(m["title"] for m in data["movies"])
        seed = next(m for m in sorted(data["movies"], key=lambda m: (-m["vote_count"], m["id"])) if titles[m["title"]] == 1 and m["overview"] and m["genres"] and m["release_year"] and m["title"].isalpha() and len(m["title"]) >= 4)
        page.get_by_role("combobox", name="Retrieval method").select_option("lexical")
        page.locator("#meaning-query").fill(seed["title"])
        page.locator(".meaning-form button[type=submit]").click()
        expect(navigation.get_by_role("button", name="Discover", exact=True)).to_have_class("active")
        expect(page.get_by_role("heading", name="Search results", exact=True)).to_be_visible()
        expect(page.get_by_text("BM25 keyword matches", exact=False)).to_be_visible()
        expect(page.locator(".movie-card").first).to_have_attribute("aria-label", f"View {seed['title']}")
        page.locator("#meaning-query").fill("why first")
        page.locator(".meaning-form button[type=submit]").click()
        expect(page.get_by_text("Catalog synopsis:", exact=False)).to_be_visible()
        page.locator("#meaning-query").fill(f"more like {seed['title']}")
        page.locator(".meaning-form button[type=submit]").click()
        expect(page.get_by_text(f"Catalog connections to {seed['title']}", exact=False)).to_be_visible()
        expect(page.locator(".movie-card").first).to_be_visible()
        expect(page.get_by_role("button", name=f"View {seed['title']}", exact=True)).to_have_count(0)
        page.get_by_role("button", name="Start over", exact=True).click()
        page.locator("#meaning-query").fill(f"year: {seed['release_year']}")
        page.locator(".meaning-form button[type=submit]").click()
        expect(page.get_by_text(f"Released {seed['release_year']}", exact=False)).to_be_visible()
        expect(page.locator(".movie-card").first).to_be_visible()
        matching_titles = {m["title"] for m in data["movies"] if m["release_year"] == seed["release_year"]}
        assert all(title in matching_titles for title in page.locator(".movie-card h3").all_text_contents())
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Discovery mobile width overflow"
        page.get_by_role("button", name="Discover", exact=True).click()
        group = page.locator(".group-night")
        group.locator("summary").click()
        favorites = sorted(data["movies"],key=lambda m:(-m["vote_count"],m["id"]))[:2]
        for index, favorite in enumerate(favorites,1):
            group.get_by_label(f"Viewer {index}").select_option(str(favorite["id"]))
        group.get_by_role("button",name="Find group picks").click()
        expect(group.get_by_role("status")).to_contain_text("group picks")
        expect(group.locator(".movie-card").first).to_be_visible()
        for favorite in favorites:
            expect(group.get_by_role("button",name=f"View {favorite['title']}",exact=True)).to_have_count(0)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Group picker mobile width overflow"
        assert not errors, errors
        assert not api_calls, "Static catalog unexpectedly called a private API"
        browser.close()
    print(f"Verified real catalog ({len(data['movies'])} movies), evidence, stars, preferences, recommendations and mobile layout.")


if __name__ == "__main__":
    main(sys.argv[1])
