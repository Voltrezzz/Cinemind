import unittest
from dataclasses import replace
from cinemind.demo import DEMO_MOVIES
from cinemind.personalization import rank


class PersonalizationTests(unittest.TestCase):
    def test_cold_start_and_known_items_excluded(self):
        cold = rank(DEMO_MOVIES, {})
        self.assertFalse(cold["personalized"])
        self.assertEqual(cold["items"][0]["movie"]["id"], -1)
        neutral = rank(DEMO_MOVIES, {-1: {"rating": 3, "watchlisted": True}})
        self.assertFalse(neutral["personalized"])
        self.assertNotIn(-1, [item["movie"]["id"] for item in neutral["items"]])

    def test_like_and_dislike_reverse_affinity(self):
        liked = rank(DEMO_MOVIES, {-1: {"rating": 5, "watchlisted": False}})
        disliked = rank(DEMO_MOVIES, {-1: {"rating": 1, "watchlisted": False}})
        self.assertTrue(liked["personalized"])
        like = {item["movie"]["id"]: item for item in liked["items"]}
        dislike = {item["movie"]["id"]: item for item in disliked["items"]}
        self.assertGreater(like[-4]["affinity"], 0)
        self.assertLess(dislike[-4]["affinity"], 0)
        self.assertIn("The Last Signal", like[-4]["because"])
        self.assertEqual(dislike[-4]["because"], [])
        self.assertGreater(like[-4]["score"], dislike[-4]["score"])

    def test_watchlist_is_weaker_than_rating_and_source_isolated(self):
        watched = rank(DEMO_MOVIES, {-1: {"rating": None, "watchlisted": True}})
        liked = rank(DEMO_MOVIES, {-1: {"rating": 5, "watchlisted": True}})
        self.assertTrue(watched["personalized"])
        self.assertLess(watched["items"][0]["affinity"], liked["items"][0]["affinity"])
        self.assertFalse(rank(DEMO_MOVIES, {123: {"rating": 5, "watchlisted": True}})["personalized"])
        with self.assertRaises(ValueError):
            rank([DEMO_MOVIES[0], replace(DEMO_MOVIES[1], source="tmdb")], {})

    def test_empty_and_limits(self):
        self.assertEqual(rank([], {})["items"], [])
        self.assertEqual(rank(DEMO_MOVIES, {m.id: {"rating": 5, "watchlisted": False} for m in DEMO_MOVIES})["items"], [])
        self.assertEqual(len(rank(DEMO_MOVIES, {}, 2)["items"]), 2)
        with self.assertRaises(ValueError):
            rank(DEMO_MOVIES, {}, 0)
