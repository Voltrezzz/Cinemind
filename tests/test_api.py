import tempfile
import unittest
from pathlib import Path
from importlib.util import find_spec

from cinemind.catalog import Catalog
from cinemind.demo import DEMO_MOVIES


@unittest.skipUnless(find_spec("fastapi") and find_spec("httpx"), "Install the test extra")
class APITests(unittest.TestCase):
    def test_catalog_routes(self):
        from fastapi.testclient import TestClient
        from cinemind.api import create_app

        with tempfile.TemporaryDirectory() as tmp:
            db = Catalog("sqlite:///" + str(Path(tmp) / "api.db"))
            db.init()
            db.upsert(DEMO_MOVIES)
            with TestClient(create_app(db)) as client:
                self.assertEqual(client.get("/api/health").json(), {"status": "ok"})
                self.assertEqual(client.get("/").status_code, 200)
                self.assertEqual(client.get("/static/app.js").status_code, 200)
                response = client.get("/api/movies", params={"genre": "Thriller", "min_rating": 8})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["total"], 2)
                self.assertEqual(client.get("/api/movies/-1").json()["source"], "demo")
                self.assertEqual(client.get("/api/movies/999").status_code, 404)
                self.assertIn("Drama", client.get("/api/genres").json()["items"])
                self.assertEqual(client.get("/api/movies?page=0").status_code, 422)
                self.assertEqual(client.get("/api/movies?sort=invalid").status_code, 422)
                recs = client.get("/api/movies/-1/recommendations?limit=2")
                self.assertEqual(recs.status_code, 200)
                self.assertEqual(recs.json()["method"], "tfidf-cosine-v1")
                self.assertEqual(len(recs.json()["items"]), 2)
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
