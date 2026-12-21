import unittest

from cinemind.explanations import excerpt
from cinemind.models import Movie
from cinemind.recommendation import Recommender
from cinemind.personalization import rank


def film(mid, overview, genres=()):
    return Movie(mid, f"Movie {mid}", overview, 2024, 7, 50, None, genres, "demo")


class ExplanationTests(unittest.TestCase):
    def test_pair_evidence_matches_original_metadata_and_score(self):
        seed = film(-1, "A forest near a city.", ("Mystery",))
        candidate = film(-2, "The forest conceals a secret.", ("Mystery",))
        item, = Recommender([seed, candidate]).rank(-1)
        evidence = item["explanation"]
        self.assertEqual(evidence["shared_genres"], ["Mystery"])
        self.assertEqual(evidence["shared_terms"], ["forest"])
        self.assertAlmostEqual(evidence["genre_contribution"] + evidence["plot_contribution"],
                               item["similarity"], places=5)
        for movie, source in zip((seed, candidate), evidence["sources"]):
            self.assertEqual(source["movie_id"], movie.id)
            self.assertEqual(source["title"], movie.title)
            self.assertEqual(source["source"], movie.source)
            self.assertIn(source["overview_excerpt"], movie.overview)
            self.assertIn("forest", source["overview_excerpt"])

    def test_genre_only_and_empty_overview_do_not_invent_plot_matches(self):
        item, = Recommender([film(-1, "", ("Drama",)), film(-2, "ocean", ("Drama",))]).rank(-1)
        evidence = item["explanation"]
        self.assertEqual(evidence["shared_terms"], [])
        self.assertEqual(evidence["plot_contribution"], 0)
        self.assertEqual(evidence["sources"][0]["overview_excerpt"], "")

    def test_excerpt_contains_retrieved_term_and_is_literal(self):
        overview = "A" * 240 + " FOREST " + "B" * 240
        snippet = excerpt(overview, "forest")
        self.assertIn(snippet, overview)
        self.assertIn("FOREST", snippet)
        self.assertLessEqual(len(snippet), 180)

    def test_personal_evidence_distinguishes_positive_negative_and_cold_start(self):
        movies = [film(-1, "forest"), film(-2, "city"), film(-3, "forest city")]
        preferences = {-1: {"rating": 5, "watchlisted": False},
                       -2: {"rating": 1, "watchlisted": False}}
        result, = rank(movies, preferences)["items"]
        positive, negative = result["evidence"]
        self.assertEqual((positive["direction"], positive["rating"]), ("positive", 5))
        self.assertEqual((negative["direction"], negative["rating"]), ("negative", 1))
        self.assertEqual(positive["pair"]["sources"][0]["movie_id"], -1)
        self.assertEqual(negative["pair"]["sources"][0]["movie_id"], -2)
        self.assertTrue(all(not item["evidence"] for item in rank(movies, {})["items"]))
