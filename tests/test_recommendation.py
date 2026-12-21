import math
import tempfile
import unittest
from pathlib import Path
from dataclasses import replace

from cinemind.catalog import Catalog
from cinemind.demo import DEMO_MOVIES
from cinemind.models import Movie
from cinemind.recommendation import Recommender, features, sparse_cosine, popularity_baseline
from cinemind.evaluation import evaluate_demo, metrics


def movie(mid, overview="", genres=(), votes=0, source="demo"):
    return Movie(mid, f"Movie {mid}", overview, 2024, 0, votes, None, genres, source)


class RecommendationTests(unittest.TestCase):
    def test_cleaned_plot_and_genre_features(self):
        document = features(movie(-1, "An Ocean, OCEAN! and a city 2024", ("Science Fiction",)))
        self.assertEqual(document, {"plot:ocean": 2, "plot:city": 1, "genre:science fiction": 1})

    def test_idf_and_normalization(self):
        model = Recommender([movie(-1, "ocean city"), movie(-2, "ocean")])
        self.assertAlmostEqual(model.idf["plot:ocean"], 1.0)
        self.assertAlmostEqual(model.idf["plot:city"], math.log(3 / 2) + 1)
        self.assertAlmostEqual(sum(v*v for v in model.vectors[-1].values()), 1)
        self.assertAlmostEqual(sparse_cosine(model.vectors[-1], model.vectors[-1]), 1)
        self.assertAlmostEqual(sparse_cosine(model.vectors[-1], model.vectors[-2]),
                               1 / math.sqrt(1 + (math.log(3 / 2) + 1)**2))

    def test_ranking_excludes_seed_and_disjoint(self):
        model = Recommender([movie(-1, "river forest", ("Mystery",)),
                             movie(-2, "river forest", ("Mystery",)),
                             movie(-3, "forest", ("Mystery",)),
                             movie(-4, "satellite", ("Science Fiction",))])
        ranked = model.rank(-1)
        self.assertEqual([r["movie"]["id"] for r in ranked], [-2, -3])
        self.assertAlmostEqual(ranked[0]["similarity"], 1)
        self.assertEqual(ranked[0]["shared_genres"], ["Mystery"])
        self.assertCountEqual(ranked[0]["shared_terms"], ["forest", "river"])
        self.assertGreater(ranked[0]["similarity"], ranked[1]["similarity"])
        self.assertEqual(len(model.rank(-1, 1)), 1)

    def test_missing_and_empty_features(self):
        model = Recommender([movie(-1, "the and"), movie(-2, "forest")])
        self.assertEqual(model.rank(-1), [])
        with self.assertRaises(KeyError):
            model.rank(-99)
        with self.assertRaises(ValueError):
            model.rank(-1, 0)

    def test_tie_break_by_votes_then_id(self):
        model = Recommender([movie(-1, "river"), movie(-2, "river", votes=20),
                             movie(-3, "river", votes=30), movie(-4, "river", votes=30)])
        self.assertEqual([r["movie"]["id"] for r in model.rank(-1)], [-4, -3, -2])

    def test_catalog_snapshot_is_source_isolated_and_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Catalog("sqlite:///" + str(Path(tmp) / "rec.db"))
            db.init()
            db.upsert(DEMO_MOVIES)
            db.upsert([movie(123, "signal from tomorrow", source="tmdb")])
            self.assertEqual(len(db.recommendation_movies(-1)), 6)
            self.assertEqual([m.id for m in db.recommendation_movies(123)], [123])
            self.assertEqual(db.recommendation_movies(999), [])
            db.upsert([replace(DEMO_MOVIES[0], genres=())])
            self.assertEqual(next(m for m in db.recommendation_movies(-1) if m.id == -1).genres, ())

    def test_reject_mixed_sources(self):
        with self.assertRaises(ValueError):
            Recommender([movie(-1), movie(1, source="tmdb")])

    def test_popularity_baseline_and_metrics(self):
        self.assertEqual(popularity_baseline(DEMO_MOVIES, -1, 2), [-3, -4])
        self.assertEqual(metrics([1, 1, 2], {1, 2}, 3),
                         {"precision": 2/3, "recall": 1, "mrr": 1})
        report = evaluate_demo()
        self.assertEqual(report["queries"], 3)
        for result in report["mean_metrics"].values():
            self.assertTrue(all(0 <= metric <= 1 for metric in result.values()))


if __name__ == "__main__":
    unittest.main()
