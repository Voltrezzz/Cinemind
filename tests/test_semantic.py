import unittest
import tempfile
from dataclasses import replace
from pathlib import Path

from cinemind.catalog import Catalog
from cinemind.demo import DEMO_MOVIES
from cinemind.semantic import ExactIndex, SemanticSearch, SemanticUnavailable, normalize, movie_document


class FakeEncoder:
    """Deterministic test fixture; not a learned embedding model."""
    def __init__(self):
        self.calls = []

    def encode(self, documents):
        self.calls.append(list(documents))
        output = []
        for text in documents:
            if "Signal" in text or "time travel" in text:
                output.append([4, 0, 0])
            elif "Dunes" in text:
                output.append([1, 1, 0])
            else:
                output.append([0, 1, 0])
        return output


class SemanticTests(unittest.TestCase):
    def test_cosine_ranking_and_paraphrase_pipeline(self):
        model = SemanticSearch(FakeEncoder, ExactIndex)
        result = model.search(DEMO_MOVIES, "time travel", 2)
        self.assertEqual([item["movie"]["id"] for item in result], [-1, -4])
        self.assertAlmostEqual(result[0]["similarity"], 1.0)
        self.assertAlmostEqual(result[1]["similarity"], 0.707107)
        self.assertNotIn("time travel", movie_document(DEMO_MOVIES[0]).lower())

    def test_cache_invalidates_when_index_content_changes(self):
        encoder = FakeEncoder()
        search = SemanticSearch(lambda: encoder, ExactIndex)
        search.search(DEMO_MOVIES, "time travel")
        search.search(list(reversed(DEMO_MOVIES)), "other")
        self.assertEqual([len(call) for call in encoder.calls], [6, 1, 1])
        movies = [replace(DEMO_MOVIES[0], overview="New plot"), *DEMO_MOVIES[1:]]
        search.search(movies, "time travel")
        self.assertEqual([len(call) for call in encoder.calls], [6, 1, 1, 6, 1])

    def test_empty_catalog_does_not_load_model(self):
        def unavailable():
            raise AssertionError("Should not load model")
        self.assertEqual(SemanticSearch(unavailable, ExactIndex).search([], "query"), [])

    def test_switching_catalogs_preserves_separate_indexes(self):
        encoder = FakeEncoder()
        search = SemanticSearch(lambda: encoder, ExactIndex)
        real = [replace(DEMO_MOVIES[0], id=101, source="tmdb")]
        search.search(DEMO_MOVIES, "time travel")
        search.search(real, "time travel")
        search.search(DEMO_MOVIES, "other")
        self.assertEqual([len(call) for call in encoder.calls], [6, 1, 1, 1, 1])
        self.assertEqual(set(search.indexes), {"demo", "tmdb"})

    def test_invalid_query_and_vectors(self):
        with self.assertRaises(ValueError):
            SemanticSearch(FakeEncoder, ExactIndex).search(DEMO_MOVIES, " ")
        for vector in ([], [0, 0], [float("nan")]):
            with self.assertRaises(ValueError):
                normalize(vector)
        with self.assertRaises(ValueError):
            ExactIndex([[1, 0]]).search([1, 0, 1], 1)

    def test_provider_failure_reported(self):
        def unavailable():
            raise ImportError("missing optional package")
        with self.assertRaises(SemanticUnavailable):
            SemanticSearch(unavailable, ExactIndex).search(DEMO_MOVIES, "query")

    def test_catalog_prefers_real_data_and_never_mixes(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Catalog("sqlite:///" + str(Path(tmp) / "semantic.db"))
            db.init()
            self.assertEqual(db.semantic_movies(), [])
            db.upsert(DEMO_MOVIES)
            self.assertEqual(len(db.semantic_movies()), 6)
            db.upsert([replace(DEMO_MOVIES[0], id=123, source="tmdb")])
            self.assertEqual([m.id for m in db.semantic_movies()], [123])
            self.assertEqual(len(db.semantic_movies("demo")), 6)
            with self.assertRaises(ValueError):
                db.semantic_movies("wrong")


if __name__ == "__main__":
    unittest.main()
