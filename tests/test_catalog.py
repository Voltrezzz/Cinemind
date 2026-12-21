import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from cinemind.catalog import Catalog
from cinemind.demo import DEMO_MOVIES


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Catalog("sqlite:///" + str(Path(self.temp.name) / "catalog.db"))
        self.db.init()
        self.db.upsert(DEMO_MOVIES)

    def tearDown(self):
        self.temp.cleanup()

    def test_idempotent_import_updates_record_and_genres(self):
        movie = replace(DEMO_MOVIES[0], title="Updated Movie", genres=("Drama",))
        self.db.upsert(DEMO_MOVIES)
        self.db.upsert([movie])
        self.assertEqual(self.db.search()["total"], len(DEMO_MOVIES))
        self.assertEqual(self.db.get(movie.id), movie)

    def test_text_and_combined_filters(self):
        found = self.db.search(q="SIGNAL", genre="Thriller", year=2024, min_rating=8)
        self.assertEqual([m["title"] for m in found["items"]], ["The Last Signal"])
        self.assertEqual(self.db.search(q="archivist")["total"], 1)
        self.assertEqual(self.db.search(genre="Drama", year=2024)["total"], 0)

    def test_safe_search(self):
        for malicious in ("' OR 1=1 --", "%", "_"):
            self.assertEqual(self.db.search(q=malicious)["total"], 0)
        self.assertEqual(self.db.search()["total"], 6)

    def test_pagination_and_order(self):
        first = self.db.search(sort="newest", page=1, page_size=2)
        second = self.db.search(sort="newest", page=2, page_size=2)
        self.assertEqual(first["total_pages"], 3)
        self.assertEqual([m["release_year"] for m in first["items"]], [2025, 2024])
        self.assertEqual([m["release_year"] for m in second["items"]], [2023, 2022])
        self.assertEqual(self.db.search(sort="title")["items"][0]["title"], "Beyond the Dunes")

    def test_genres_and_missing_movie(self):
        self.assertIn("Science Fiction", self.db.genres())
        self.assertIsNone(self.db.get(99999))
        self.assertEqual(self.db.get(-1).as_dict()["source"], "demo")

    def test_validation(self):
        for args in ({"sort": "invalid"}, {"page": 0}, {"page_size": 101},
                     {"min_rating": 11}, {"year": 1000}):
            with self.assertRaises(ValueError):
                self.db.search(**args)


if __name__ == "__main__":
    unittest.main()
