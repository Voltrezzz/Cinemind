import tempfile
import unittest
from pathlib import Path
from importlib.util import find_spec

from cinemind.catalog import Catalog
from cinemind.demo import DEMO_MOVIES


@unittest.skipUnless(find_spec("fastapi") and find_spec("httpx"), "Install the test extra")
class APITests(unittest.TestCase):
    def test_accounts_and_private_preferences(self):
        from fastapi.testclient import TestClient
        from cinemind.api import create_app

        with tempfile.TemporaryDirectory() as tmp:
            db = Catalog("sqlite:///" + str(Path(tmp) / "profiles.db"))
            db.init()
            db.upsert(DEMO_MOVIES)
            app = create_app(db)
            headers = {"X-Cinemind-Action": "1"}
            with TestClient(app) as a, TestClient(app) as b:
                self.assertEqual(a.get("/api/me").status_code, 401)
                creds = {"username": "viewer_a", "password": "example-password-123"}
                self.assertEqual(a.post("/api/auth/register", json=creds).status_code, 403)
                response = a.post("/api/auth/register", json=creds, headers=headers)
                self.assertEqual(response.status_code, 201)
                self.assertIn("HttpOnly", response.headers["set-cookie"])
                self.assertIn("SameSite=strict", response.headers["set-cookie"])
                self.assertEqual(a.get("/api/me").headers["cache-control"], "no-store")
                self.assertEqual(b.post("/api/auth/register", json={**creds, "username":"viewer_b"}, headers=headers).status_code, 201)
                pref = {"rating": 5, "watchlisted": True}
                self.assertEqual(a.put("/api/me/preferences/-1", json=pref, headers=headers).status_code, 200)
                self.assertEqual(a.put("/api/me/preferences/-1", json={**pref, "rating": 6}, headers=headers).status_code, 422)
                self.assertEqual(a.put("/api/me/preferences/99999", json=pref, headers=headers).status_code, 404)
                self.assertEqual(b.get("/api/me/preferences").json()["items"], [])
                self.assertEqual(a.get("/api/me/preferences").json()["items"][0]["rating"], 5)
                self.assertTrue(a.get("/api/me/recommendations").json()["personalized"])
                self.assertFalse(b.get("/api/me/recommendations").json()["personalized"])
                self.assertEqual(a.put("/api/me/preferences/-1", json={"rating":3.5,"watchlisted":True,"seen":True},headers=headers).status_code,200)
                self.assertEqual(a.put("/api/me/preferences/-1", json={"rating":3.2,"watchlisted":True,"seen":True},headers=headers).status_code,422)
                self.assertEqual(b.put("/api/me/preferences/-1", json={"rating":4.5,"watchlisted":False,"seen":True},headers=headers).status_code,200)
                self.assertEqual(a.get("/api/movies/-1/community-ratings").json()["mean"],4)
                self.assertEqual(a.post("/api/me/friends",json={"username":"viewer_b","action":"request"},headers=headers).status_code,200)
                self.assertEqual(a.get("/api/me/social").json()["activity"],[])
                self.assertEqual(b.post("/api/me/friends",json={"username":"viewer_a","action":"accept"},headers=headers).status_code,200)
                self.assertEqual(a.get("/api/me/social").json()["activity"][0]["rating"],4.5)
                self.assertEqual(b.post("/api/me/suggestions",json={"username":"viewer_a","movie_id":-1},headers=headers).status_code,200)
                self.assertEqual(a.get("/api/me/social").json()["suggestions"][0]["movie"]["id"],-1)
                self.assertEqual(a.get("/api/me/social").headers["cache-control"],"no-store")
                self.assertEqual(a.post("/api/auth/logout", headers=headers).status_code, 200)
                self.assertEqual(a.get("/api/me/preferences").status_code, 401)
                self.assertEqual(a.post("/api/auth/login", json=creds, headers=headers).status_code, 200)
                self.assertEqual(a.get("/api/me/preferences").json()["items"][0]["rating"], 3.5)
                self.assertTrue(a.get("/api/me/preferences").json()["items"][0]["seen"])

    def test_catalog_routes(self):
        from fastapi.testclient import TestClient
        from cinemind.api import create_app

        with tempfile.TemporaryDirectory() as tmp:
            db = Catalog("sqlite:///" + str(Path(tmp) / "api.db"))
            db.init()
            db.upsert(DEMO_MOVIES)
            with TestClient(create_app(db)) as client:
                self.assertEqual(client.get("/api/health").json(), {"status": "ok"})
                self.assertEqual(client.get("/api/catalog").json(), {"counts": {"tmdb": 0, "demo": 6}, "active_source": "demo"})
                self.assertEqual(client.get("/api/movies?source=tmdb").json()["total"], 0)
                self.assertEqual(client.get("/").status_code, 200)
                self.assertEqual(client.get("/static/app.js").status_code, 200)
                response = client.get("/api/movies", params={"genre": "Thriller", "min_rating": 8})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["total"], 2)
                self.assertEqual(client.get("/api/movies/-1").json()["source"], "demo")
                self.assertEqual(client.get("/api/movies/999").status_code, 404)
                feed = client.get("/api/catalog/feed?source=demo&limit=2").json()
                self.assertEqual(len(feed["items"]), 2)
                self.assertEqual(client.get("/api/catalog/feed?source=demo",params={"cursor":"!"}).status_code,400)
                self.assertEqual(client.get("/api/catalog/feed?source=tmdb",params={"cursor":feed["next_cursor"]}).status_code,400)
                self.assertIn("Drama", client.get("/api/genres").json()["items"])
                self.assertEqual(client.get("/api/movies?page=0").status_code, 422)
                self.assertEqual(client.get("/api/movies?sort=invalid").status_code, 422)
                recs = client.get("/api/movies/-1/recommendations?limit=2")
                self.assertEqual(recs.status_code, 200)
                self.assertEqual(recs.json()["method"], "tfidf-cosine-v1")
                self.assertEqual(len(recs.json()["items"]), 2)
                evidence = recs.json()["items"][0]["explanation"]
                self.assertEqual(evidence["method"], "catalog-evidence-v1")
                self.assertEqual(evidence["sources"][0]["movie_id"], -1)
                self.assertNotIn(-1, [r["movie"]["id"] for r in recs.json()["items"]])
                self.assertEqual(client.get("/api/movies/999/recommendations").status_code, 404)
                self.assertEqual(client.get("/api/movies/-1/recommendations?limit=51").status_code, 422)

    def test_semantic_routes_with_injected_encoder(self):
        from fastapi.testclient import TestClient
        from cinemind.api import create_app
        from cinemind.semantic import SemanticSearch, ExactIndex
        from test_semantic import FakeEncoder

        with tempfile.TemporaryDirectory() as tmp:
            db = Catalog("sqlite:///" + str(Path(tmp) / "semantic-api.db"))
            db.init()
            db.upsert(DEMO_MOVIES)
            with TestClient(create_app(db, SemanticSearch(FakeEncoder, ExactIndex))) as client:
                result = client.get("/api/semantic-search", params={"q": "time travel", "limit": 2})
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json()["items"][0]["movie"]["id"], -1)
                self.assertEqual(client.get("/api/semantic-search?q=%20").status_code, 422)
                self.assertEqual(client.get("/api/semantic-search?q=film&source=tmdb").json()["items"], [])

    def test_phase7_protections_and_cache_invalidation(self):
        from dataclasses import replace
        from fastapi.testclient import TestClient
        from cinemind.api import create_app
        from cinemind.config import Settings

        with tempfile.TemporaryDirectory() as tmp:
            db = Catalog("sqlite:///" + str(Path(tmp) / "phase7.db"))
            db.init()
            db.upsert(DEMO_MOVIES)
            headers = {"X-Cinemind-Action": "1"}
            with TestClient(create_app(db, settings=Settings(db.url, "", True)), base_url="https://testserver") as client:
                self.assertIn("frame-ancestors 'none'", client.get("/").headers["content-security-policy"])
                creds = {"username":"secure_viewer", "password":"example-password-123"}
                created = client.post("/api/auth/register", json=creds, headers=headers)
                self.assertEqual(created.status_code, 201)
                self.assertIn("Secure", created.headers["set-cookie"])
                self.assertEqual(client.get("/api/me").status_code, 200)
                self.assertEqual(client.post("/api/auth/login", content=b"x" * 17000, headers=headers).status_code, 413)
                first = client.get("/api/movies/-1/recommendations").json()
                db.upsert([replace(DEMO_MOVIES[0], id=-999, title="New match")])
                updated = client.get("/api/movies/-1/recommendations").json()
                self.assertEqual(updated["catalog_size"], first["catalog_size"] + 1)
                for _ in range(8):
                    self.assertEqual(client.post("/api/auth/login", json={}, headers=headers).status_code, 422)
                self.assertEqual(client.post("/api/auth/login", json={}, headers=headers).status_code, 429)
