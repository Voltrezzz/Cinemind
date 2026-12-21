import tempfile
import unittest
from pathlib import Path
from dataclasses import replace

from cinemind.cache import CatalogModelCache
from cinemind.catalog import Catalog
from cinemind.demo import DEMO_MOVIES
from cinemind.personalization import rank, rank_model
from cinemind.benchmark import benchmark, read_sqlite_catalog


class CacheTests(unittest.TestCase):
    def test_reuses_fit_and_invalidates_after_upsert(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Catalog("sqlite:///" + str(Path(tmp) / "test.db"))
            db.init()
            db.upsert(DEMO_MOVIES)
            cache = CatalogModelCache(db)
            first = cache.get("demo")
            self.assertIs(first, cache.get(movie_id=DEMO_MOVIES[0].id))
            self.assertIsNone(cache.get(movie_id=1234567))
            # Account-specific results cannot be accidentally reused across users.
            prefs = {DEMO_MOVIES[0].id: {"rating": 5, "watchlisted": True}}
            self.assertEqual(rank(DEMO_MOVIES, prefs), rank_model(first, prefs))
            self.assertNotEqual(rank_model(first, prefs), rank_model(first, {}))
            movie = replace(DEMO_MOVIES[0], title="Updated title")
            db.upsert([movie])
            second = cache.get("demo")
            self.assertIsNot(first, second)
            self.assertEqual(second.movies[movie.id].title, "Updated title")

    def test_sources_and_batched_lookup(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Catalog("sqlite:///" + str(Path(tmp) / "test.db"))
            db.init()
            db.upsert(DEMO_MOVIES)
            cache = CatalogModelCache(db)
            self.assertIs(cache.get(), cache.get("demo"))
            real = replace(DEMO_MOVIES[0], id=100, source="tmdb")
            db.upsert([real])
            self.assertEqual(list(cache.get().movies), [100])
            self.assertEqual(len(cache.get("demo").movies), len(DEMO_MOVIES))
            ids = [100, DEMO_MOVIES[0].id, 100, 99999]
            self.assertEqual(set(db.get_many(ids)), {100, DEMO_MOVIES[0].id})

    def test_benchmark_read_only_and_output_parity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "benchmark.db"
            db = Catalog("sqlite:///" + str(path))
            db.init()
            db.upsert(DEMO_MOVIES)
            report = benchmark(read_sqlite_catalog(path, "demo"), 3)
            self.assertEqual(report["movies"], len(DEMO_MOVIES))
            self.assertEqual(report["queries"], 3)
            self.assertTrue(report["identical_top_k"])
            self.assertFalse(report["quality_evaluation"])
