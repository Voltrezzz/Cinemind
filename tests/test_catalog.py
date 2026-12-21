import tempfile
import sqlite3
from contextlib import closing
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

    def test_real_movies_take_priority_and_sources_stay_separate(self):
        real = replace(DEMO_MOVIES[0], id=42, source="tmdb", genres=("Action",), backdrop_path="/backdrop.jpg")
        self.db.upsert([real])
        self.assertEqual(self.db.source_counts(), {"tmdb": 1, "demo": 6})
        self.assertEqual(self.db.search()["total"], 1)
        self.assertEqual(self.db.search(source="demo")["total"], 6)
        self.assertEqual(self.db.genres(), ["Action"])
        self.assertEqual(self.db.get(42), real)
        self.assertEqual(self.db.semantic_movies(), [real])

    def test_existing_database_migration_preserves_movies(self):
        path = Path(self.temp.name) / "legacy.db"
        with closing(sqlite3.connect(path)) as conn, conn:
            conn.execute("CREATE TABLE movies(id INTEGER PRIMARY KEY, title TEXT, overview TEXT, release_year INTEGER, rating REAL, vote_count INTEGER, poster_path TEXT, source TEXT)")
            conn.execute("INSERT INTO movies VALUES (1,'Old movie','Plot',2020,7,30,'/old.jpg','tmdb')")
        legacy = Catalog("sqlite:///" + str(path))
        legacy.init()
        legacy.init()
        self.assertEqual(legacy.get(1).title, "Old movie")
        self.assertIsNone(legacy.get(1).backdrop_path)


if __name__ == "__main__":
    unittest.main()
