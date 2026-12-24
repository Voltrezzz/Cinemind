import math
import unittest

from cinemind.collaborative import ItemCollaborative
from cinemind.export_collaborative import public_model
from cinemind.ranking_evaluation import Dataset, Rating


class CollaborativeTests(unittest.TestCase):
    def setUp(self):
        self.training = tuple(
            [Rating(u, movie, 5, 1) for u in range(1, 6) for movie in (1, 2, 4)] +
            [Rating(u, 3, 5, 1) for u in range(1, 5)] +
            [Rating(u, 4, 4, 1) for u in range(6, 16)] +
            [Rating(5, 3, 2, 1), Rating(8, 5, 5, 1), Rating(9, 6, 4, 1)])
        self.candidates = frozenset(range(1, 7))
        self.model = ItemCollaborative(self.training, self.candidates)

    def test_similarity_and_support_regularization(self):
        neighbors = self.model.associations(1)
        self.assertEqual([x.movie_id for x in neighbors], [2, 4])
        self.assertEqual(neighbors[0].co_likes, 5)
        self.assertAlmostEqual(neighbors[0].score, 5 / 15)
        self.assertAlmostEqual(neighbors[1].score, 5 / math.sqrt(5 * 15) * 5 / 15)
        self.assertEqual(self.model.associations(5), ())
        self.assertEqual(self.model.associations(999), ())

    def test_signed_inference_and_popularity_fallback(self):
        self.assertEqual(self.model.rank(99, (Rating(99, 1, 5, 2),), 2), [2, 4])
        self.assertEqual(self.model.rank(99, (Rating(99, 1, 1, 2),), 3), [3, 5, 6])
        self.assertEqual(self.model.rank(99, (), 2), [4, 1])
        self.assertEqual(self.model.rank(99, (Rating(99, 1, 3, 2),), 2), [4, 2])
        self.assertNotIn(1, self.model.rank(99, (Rating(99, 1, 5, 2),), 10))
        self.assertEqual(len(self.model.rank(99, (), 10)), 6)

    def test_public_export_joins_only_unambiguous_tmdb_ids(self):
        dataset = Dataset({x: () for x in self.candidates}, self.training,
                          {1: 11, 2: 22, 3: 33, 4: 44, 5: 44, 6: 66}, {'ratings.csv': 'test'})
        model = public_model(dataset, {11, 22, 33, 44}, 'fixture')
        self.assertEqual(model['mapped_movies'], 3)
        self.assertEqual(model['covered_movies'], 2)
        self.assertEqual(set(model['neighbors']), {11, 22})
        self.assertEqual(model['neighbors'][11], [{'movie_id': 22, 'score': round(5 / 15, 8), 'co_likes': 5}])
        self.assertEqual(set(model['neighbors'][11][0]), {'movie_id', 'score', 'co_likes'})
        self.assertTrue(model['noncommercial_only'])
        self.assertNotIn('users', model)
        self.assertNotIn('ratings', model)

    def test_invalid_configuration(self):
        with self.assertRaises(ValueError):
            ItemCollaborative(self.training, self.candidates, min_support=0)
        with self.assertRaises(ValueError):
            self.model.rank(1, (), 0)


if __name__ == '__main__':
    unittest.main()
