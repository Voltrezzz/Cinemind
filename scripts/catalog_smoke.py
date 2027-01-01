"""Smoke-test the actual real-catalog Pages release. No TMDB token required."""
import sys
import json
from math import isfinite
from urllib.request import urlopen
from urllib.parse import urljoin
from playwright.sync_api import sync_playwright, expect
from browser_smoke import ready
from supabase_fixture import SupabaseFixture, login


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
        trailers = [m for m in enriched if m["details"].get("trailer")]
        india = [m for m in enriched if (m["details"].get("providers") or {}).get("IN")]
        print(f"Catalog coverage: {len(trailers)} trailers, {len(india)} Indian listings, {len(enriched)} films")
        assert trailers and india
        for movie in enriched:
            detail = movie["details"]
            assert set(detail) - {"trailer","providers"} in ({"runtime", "original_language", "cast", "directors", "keywords", "fetched_at"}, {"runtime", "original_language", "cast", "directors", "keywords", "fetched_at", "reviews"})
            for field in ("cast", "directors", "keywords"):
                assert all(set(entity) == {"id", "name"} and entity["id"] > 0 and entity["name"] for entity in detail[field])
            if "reviews" in detail:
                assert len(detail["reviews"])<=3
                assert all(set(r)=={"id","author","excerpt","rating","date"} and len(r['excerpt'])<=240 for r in detail['reviews'])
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
        # Use the actual snapshot but exercise the playback lifecycle without
        # making CI depend on YouTube, network speed, or autoplay policies.
        media = browser.new_page(viewport={"width": 1440, "height": 1000})
        media.add_init_script("""
            Object.defineProperty(navigator,'connection',{value:Object.assign(new EventTarget(),
              {effectiveType:'4g',downlink:10,rtt:50,saveData:false})});
            localStorage.setItem('cinemind-trailer-mode','auto'); // legacy preference
            window.steps=[];
            window.YT={Player:class {
              constructor(node,opts) {
                this.mute=()=>steps.push('mute');
                this.playVideo=()=>{steps.push('play');opts.events.onStateChange({data:1});};
                this.destroy=()=>steps.push('destroy');
                opts.events.onReady({target:this});
              }
            }};
        """)
        media.goto(url)
        hero = media.locator(".hero-carousel")
        expect(hero.locator(".hero-indicators button")).to_have_count(6)
        hero.get_by_role("button",name="Pause slideshow").click()
        hero.get_by_role("button",name="Next featured movie").click()
        expect(hero.locator("h1")).to_have_count(1)
        for dot in hero.locator(".hero-indicators button").all():
            dot.click()
            if hero.get_by_role("button",name="Play trailer",exact=True).count():
                break
        expect(hero.locator(".trailer-actions")).to_have_count(1)
        expect(hero.locator(".hero-overview")).to_be_visible()
        expect(hero.locator(".trailer-player")).to_have_count(0)
        # A fast connection and a legacy autoplay setting must not start playback.
        media.wait_for_timeout(4500)
        expect(hero.locator(".trailer-player")).to_have_count(0)
        assert not media.evaluate("steps"), "Artwork must be the default before manual playback"
        initial_cover = hero.locator(".hero-cover").bounding_box()
        initial_hero = hero.bounding_box()
        hero.get_by_role("button",name="Play trailer",exact=True).click()
        expect(hero.locator(".trailer-player")).to_be_visible(timeout=10000)
        assert abs(initial_cover["height"] - hero.locator(".hero-cover").bounding_box()["height"]) <= 1
        assert abs(initial_hero["height"] - hero.bounding_box()["height"]) <= 1
        media.wait_for_function("steps.includes('play')")
        assert media.evaluate("steps.slice(0,2)") == ["mute","play"]
        # The preview occupies the entire artwork area, and neither the
        # caption nor the transport may obscure the native player.
        for width, height in [(1440, 1000), (910, 880), (390, 844)]:
            media.set_viewport_size({"width":width,"height":height})
            hero.locator(".hero-cover").scroll_into_view_if_needed()
            expect(hero.locator(".trailer-player")).to_be_visible(timeout=10000)
            cover = hero.locator(".hero-cover").bounding_box()
            player = hero.locator(".trailer-player").bounding_box()
            bounds = hero.bounding_box()
            assert abs(player["width"] - bounds["width"]) <= 3, (width, player, bounds)
            assert all(abs(player[k] - cover[k]) <= 1 for k in cover), (width, player, cover)
            for selector in ("h1", ".hero-commands", ".hero-controls"):
                rect = hero.locator(selector).bounding_box()
                assert rect["y"] >= player["y"] + player["height"] - 1, (width, selector, rect)
                assert rect["x"] + rect["width"] <= bounds["x"] + bounds["width"] + 1
            assert media.evaluate("document.documentElement.scrollWidth <= innerWidth")
        media.set_viewport_size({"width":1440,"height":1000})
        hero.get_by_role("button",name="Static image").click()
        expect(hero.locator(".trailer-player")).to_have_count(0)
        expect(hero.locator(".hero-overview")).to_be_visible()
        assert abs(initial_cover["height"] - hero.locator(".hero-cover").bounding_box()["height"]) <= 1
        assert abs(initial_hero["height"] - hero.bounding_box()["height"]) <= 1
        hero.get_by_role("button",name="Explore film").click()
        film = media.get_by_role("dialog")
        expect(film.locator(".trailer-player")).to_have_count(0)
        media.wait_for_timeout(1200)
        expect(film.locator(".trailer-player")).to_have_count(0)
        expect(film.get_by_role("link",name="View on YouTube")).to_be_visible()
        film.get_by_role("button",name="Play trailer").click()
        expect(film.locator(".trailer-player")).to_be_visible()
        expect(hero.locator(".trailer-player")).to_have_count(0)
        film.get_by_role("button",name="Static image").click()
        expect(film.get_by_label("Streaming country")).to_have_value("IN")
        film.get_by_label("Streaming country").select_option("GB")
        expect(film.get_by_label("Streaming country")).to_have_value("GB")
        media.close()
        unconfigured = browser.new_page()
        unconfigured.context.route("**/supabase-config.json",lambda route:route.fulfill(status=404,body="Not configured"))
        unconfigured.goto(url)
        expect(unconfigured.locator(".movie-card")).to_have_count(24)
        unconfigured.locator(".movie-card").first.click()
        unconfigured.get_by_role("button",name="4.5 stars",exact=True).click()
        expect(unconfigured.get_by_role("button",name="4.5 stars",exact=True)).to_have_attribute("aria-pressed","true")
        unconfigured.get_by_role("button",name="Save to account",exact=True).click()
        expect(unconfigured.get_by_text("Online accounts are not connected yet.",exact=False)).to_be_visible()
        expect(unconfigured.get_by_role("region",name="Account").get_by_role("button",name="Sign in",exact=True)).to_be_disabled()
        unconfigured.close()
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        provider=SupabaseFixture()
        provider.attach(page.context)
        errors, api_calls = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda req: api_calls.append(req.url) if "api.themoviedb.org" in req.url or "/api/" in req.url else None)
        page.goto(url)
        expect(page.get_by_text("Real TMDB movies", exact=False)).to_have_count(0)
        expect(page.get_by_role("heading",name="Filter movies",exact=True)).to_be_visible()
        expect(page.locator(".movie-card")).to_have_count(24)
        navigation = page.get_by_role("navigation", name="Main navigation")
        expect(navigation.get_by_role("button", name="AI search", exact=True)).to_have_count(0)
        expect(page.locator(".hero-carousel .hero-indicators button")).to_have_count(6)
        expect(page.locator("#meaning-query")).to_be_visible()
        expect(page.get_by_role("button", name="Sign in", exact=True)).to_be_visible()
        page.locator(".movie-card").first.click()
        guest_dialog=page.get_by_role("dialog")
        expect(guest_dialog.locator(".preference-panel + .community-chart + .watch-options")).to_be_visible()
        guest_dialog.get_by_role("button",name="4.5 stars",exact=True).click()
        expect(guest_dialog.get_by_role("button",name="4.5 stars",exact=True)).to_have_attribute("aria-pressed","true")
        expect(page.locator(".taste-pick").first).to_be_attached()
        assert not provider.preferences['alice'], "Guest draft must remain private"
        expect(guest_dialog.get_by_role("region",name="Friends who rated this film")).to_have_count(0)
        expect(guest_dialog.get_by_role("region",name="TMDB reviews")).to_be_visible()
        guest_dialog.get_by_role("button",name="Save to account",exact=True).click()
        login(page,"alice",panel_open=True)
        # Successful login returns the member to the film they were viewing.
        expect(page.get_by_role("dialog").locator("#movie-title")).to_be_visible()
        expect(page.get_by_role("dialog").get_by_role("button",name="4.5 stars",exact=True)).to_have_attribute("aria-pressed","true")
        assert next(iter(provider.preferences['alice'].values()))['rating']==4.5
        page.get_by_role("dialog").get_by_role("button",name="Clear",exact=True).click()
        expect(page.get_by_role("dialog").get_by_role("button",name="4.5 stars",exact=True)).to_have_attribute("aria-pressed","false")
        page.get_by_role("button",name="Close movie details").click()
        page.get_by_role("button", name="For you").click()
        expect(page.locator("#meaning-query")).to_be_visible()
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
        page.get_by_role("button",name="alice",exact=True).click()
        expect(page.get_by_role("region",name="Your profile")).to_be_visible()
        expect(page.get_by_role("heading",name="Film diary & library")).to_be_visible()
        page.get_by_role("button",name="Edit avatar").click()
        picker=page.get_by_role("dialog",name="Choose your avatar")
        expect(picker.locator(".icon-gallery button")).to_have_count(12)
        picker.get_by_role("button",name="Deadpool",exact=True).click()
        picker.get_by_role("button",name="Save avatar").click()
        expect(picker).to_have_count(0)
        assert provider.avatars == {"alice":"icon:deadpool"}
        page.get_by_role("button",name="Edit avatar").click()
        picture=page.locator(".profile-cover").screenshot()
        picker.locator("input[type=file]").set_input_files({"name":"test.png","mimeType":"image/png","buffer":picture})
        expect(picker.locator(".avatar-preview img")).to_be_visible()
        picker.get_by_role("button",name="Save avatar").click()
        expect(page.locator(".profile-trigger .avatar img")).to_be_visible()
        assert provider.avatars["alice"].startswith("data:image/") and len(provider.avatars["alice"])<=65536
        expect(page.get_by_role("button",name="Rated 1",exact=True)).to_be_visible()
        page.get_by_role("button",name="Rated 1",exact=True).click()
        expect(page.locator('.diary-entry')).to_have_count(1)
        page.reload()
        expect(page.get_by_role("button", name="alice",exact=True)).to_be_visible()
        expect(page.locator(".profile-trigger .avatar img")).to_be_visible()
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
        query=page.get_by_role("combobox",name="Advanced AI search")
        query.fill(seed["title"])
        expect(page.get_by_role("listbox",name="Search suggestions")).to_be_visible()
        query.press("ArrowDown")
        expect(page.locator('[role="option"][aria-selected=true]')).to_have_count(1)
        query.press("Escape")
        expect(query).to_have_attribute("aria-expanded","false")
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
        expect(group).to_have_count(0)
        navigation.get_by_role("button", name="Movie Night", exact=True).click()
        expect(group.get_by_role("heading", name="Movie Night")).to_be_visible()
        expect(page.locator(".hero-carousel, .discover-tools")).to_have_count(0)
        favorites = sorted(data["movies"],key=lambda m:(-m["vote_count"],m["id"]))[:2]
        for index, favorite in enumerate(favorites,1):
            group.get_by_label(f"Viewer {index}").select_option(str(favorite["id"]))
        group.get_by_role("button",name="Find group picks").click()
        expect(group.get_by_role("status")).to_contain_text("group picks")
        expect(group.locator(".movie-card").first).to_be_visible()
        for favorite in favorites:
            expect(group.get_by_role("button",name=f"View {favorite['title']}",exact=True)).to_have_count(0)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Group picker mobile width overflow"
        # Use two independent browser sessions with the same isolated fixture.
        page.set_viewport_size({"width":1440,"height":1000})
        page.get_by_role("button",name="Friends",exact=True).click()
        page.get_by_label("Friend's username").fill("bob")
        page.get_by_role("button",name="Send request").click()
        expect(page.get_by_text("Pending acceptance")).to_be_visible()
        bob=browser.new_page(viewport={"width":1280,"height":900})
        provider.attach(bob.context)
        bob.goto(url)
        login(bob,"bob")
        bob.get_by_role("button",name="Friends",exact=True).click()
        expect(bob.get_by_text("Incoming request")).to_be_visible()
        expect(bob.get_by_text("Watched films and recent ratings",exact=False)).to_be_visible()
        bob.get_by_role("button",name="Accept",exact=True).click()
        expect(bob.get_by_text("Friend request accepted.")).to_be_visible()
        expect(bob.locator(".friend-feed").last.locator(".friend-movie").first).to_be_visible()
        page.get_by_role("button",name="Refresh",exact=True).click()
        expect(page.get_by_text("Pending acceptance")).to_have_count(0)
        page.get_by_role("button",name="Discover",exact=True).click()
        page.locator(".movie-card").first.click()
        dialog=page.get_by_role("dialog")
        dialog.get_by_role("button",name="4.5 stars",exact=True).click()
        expect(dialog.get_by_role("button",name="4.5 stars",exact=True)).to_have_attribute("aria-pressed","true")
        dialog.get_by_label("Suggest to a friend").select_option("bob")
        dialog.get_by_role("button",name="Send suggestion").click()
        expect(dialog.get_by_text("Film suggestion sent.")).to_be_visible()
        bob.get_by_role("button",name="Refresh",exact=True).click()
        expect(bob.locator(".friend-feed").first.locator(".friend-movie").first).to_be_visible()
        bob.locator(".friend-feed").first.locator(".friend-movie").first.click()
        expect(bob.get_by_role("region",name="Friends who rated this film")).to_contain_text("@alice")
        bob.get_by_role("dialog").get_by_role("button",name="3.5 stars",exact=True).click()
        expect(bob.get_by_role("dialog").get_by_text("4.00 / 5",exact=True)).to_be_visible()
        bob.get_by_role("button",name="Close movie details").click()
        bob.get_by_role("button",name="Remove",exact=True).click()
        expect(bob.get_by_text("No connections yet.")).to_be_visible()
        expect(bob.locator(".friend-movie")).to_have_count(0)
        bob.get_by_role("button",name="bob",exact=True).click()
        bob.get_by_role("button",name="Sign out",exact=True).click()
        expect(bob.get_by_role("button",name="Sign in",exact=True)).to_be_visible()
        bob.reload()
        expect(bob.get_by_role("button",name="Sign in",exact=True)).to_be_visible()
        bob.get_by_role("button",name="Sign in",exact=True).click()
        panel=bob.get_by_role("region",name="Account")
        panel.get_by_role("button",name="Create account").click()
        panel.get_by_label("Username").fill("charlie")
        panel.get_by_label("Email").fill("charlie@example.invalid")
        panel.get_by_role("button",name="Choose avatar").click()
        bob.get_by_role("button",name="Tyler Durden").click()
        bob.get_by_role("button",name="Use avatar").click()
        panel.get_by_label("Password").fill("short77")
        assert not panel.get_by_label("Password").evaluate("el => el.validity.valid")
        panel.get_by_label("Password").fill("8charPwd")
        panel.get_by_role("button",name="Sign up",exact=True).click()
        expect(panel.get_by_text("Check your email",exact=False)).to_be_visible()
        assert provider.users["charlie"]["user_metadata"]["cinemind_icon"]=="icon:tyler"
        bob.close()
        assert not errors, errors
        assert not api_calls, "Static catalog unexpectedly called a private API"
        browser.close()
    print(f"Verified real catalog ({len(data['movies'])} movies), evidence, stars, preferences, recommendations and mobile layout.")


if __name__ == "__main__":
    main(sys.argv[1])
