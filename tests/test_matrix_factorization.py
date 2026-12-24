import json
from pathlib import Path
import shutil
import subprocess
import unittest

from cinemind.matrix_factorization import MatrixFactorization, MFConfig, fold_in, solve_spd
from cinemind.export_matrix import public_matrix
from cinemind.ranking_evaluation import Dataset, Rating


class MatrixTests(unittest.TestCase):
    def test_cholesky_and_fold_in(self):
        self.assertEqual(solve_spd([[2.0, 0.0], [0.0, 1.0]], [4.0, 3.0])[1], 3.0)
        items = {1: (0.0, [1.0]), 2: (0.0, [-1.0])}
        self.assertIsNone(fold_in([(1, 5)], items, 3, 1))
        bias, vector, count = fold_in([(1, 5), (2, 1), (1, 5), (99, 5)], items, 3, 1)
        self.assertAlmostEqual(bias, 0.0)
        self.assertAlmostEqual(vector[0], 4 / 3)
        self.assertEqual(count, 2)

    def test_model_reproducible_learns_observed_ratings_and_excludes_seen(self):
        rows = tuple(Rating(user, movie, 5.0 if (user % 2) == (movie % 2) else 1.0, 1)
                     for user in range(1, 13) for movie in range(1, 5))
        config = MFConfig(factors=4, epochs=30, learning_rate=.04, seed=7)
        model = MatrixFactorization(rows, frozenset(range(1, 6)), config)
        again = MatrixFactorization(reversed(rows), frozenset(range(1, 6)), config)
        self.assertLess(model.final_rmse, model.initial_rmse)
        self.assertEqual(model.items, again.items)
        self.assertNotIn(5, model.items)  # Missing rating is not a zero-valued training row.
        self.assertGreater(model.predict(1, 1), model.predict(1, 2))
        history = (Rating(1, 1, 5, 1), Rating(1, 2, 1, 1))
        self.assertEqual(set(model.rank(1, history, 10)), {3, 4, 5})
        self.assertEqual(set(model.rank_fold_in(1, history, 10)), {3, 4, 5})
        self.assertEqual(len(model.rank_fold_in(999, (), 2)), 2)

    def test_public_item_parameters_only_and_support_threshold(self):
        rows = tuple([Rating(user, movie, 4.0, 1) for user in range(1, 12) for movie in range(1, 5)] +
                     [Rating(1, 5, 5, 1)])
        dataset = Dataset({i: () for i in range(1, 6)}, rows, {1: 11, 2: 22, 3: 33, 4: 33, 5: 55}, {'ratings.csv': 'fixture'})
        exported = public_matrix(dataset, {11, 22, 33, 55}, 'fixture', MFConfig(factors=3, epochs=2))
        self.assertEqual(set(exported['items']), {11, 22})
        self.assertEqual(exported['covered_movies'], 2)
        self.assertEqual(exported['training_ratings'], len(rows))
        self.assertTrue(exported['noncommercial_only'])
        self.assertEqual(set(exported['items'][11]), {'bias', 'vector', 'rating_count'})
        self.assertEqual(len(exported['items'][11]['vector']), 3)
        self.assertNotIn('users', exported)
        self.assertNotIn('user_bias', exported)
        self.assertNotIn('ratings', exported)

    @unittest.skipUnless(shutil.which('node'), 'Node needed for Python/JavaScript parity')
    def test_browser_fold_in_matches_python(self):
        items = {1: (.2, [.4, -.1]), 2: (-.3, [-.7, .8]), 3: (.1, [.7, -.5]), 4: (0., [.2, -.9])}
        history = [(1, 5), (2, 1)]
        bias, vector, count = fold_in(history, items, 3.5, 2)
        data = {'source': 'tmdb', 'movies': [{'id': mid} for mid in items], 'matrix': {
            'method': 'biased-mf-sgd-v1', 'config': {'factors': 2}, 'mean': 3.5,
            'minimum_profile_ratings': 2, 'minimum_item_ratings': 10, 'fold_in_regularization': 1,
            'items': {mid: {'bias': b, 'vector': v, 'rating_count': 10} for mid, (b, v) in items.items()}}}
        script = """import {fitMatrixProfile,rankMatrix} from './web/matrix.mjs';import {readFileSync} from 'node:fs';const d=JSON.parse(readFileSync(0,'utf8'));const p={1:{rating:5},2:{rating:1}};console.log(JSON.stringify({fit:fitMatrixProfile(d,p),rank:rankMatrix(d,p)}));"""
        result = subprocess.run(['node', '--input-type=module', '-e', script], input=json.dumps(data),
                                cwd=Path(__file__).resolve().parents[1], text=True, capture_output=True, check=True)
        got = json.loads(result.stdout)
        self.assertEqual(got['fit']['matchedRatings'], count)
        self.assertAlmostEqual(got['fit']['profile']['bias'], bias)
        for actual, expected in zip(got['fit']['profile']['vector'], vector):
            self.assertAlmostEqual(actual, expected)
        for row in got['rank']['items']:
            item_bias, item_vector = items[row['movie']['id']]
            self.assertAlmostEqual(row['score'], 3.5 + bias + item_bias + sum(x*y for x,y in zip(vector,item_vector)))
        self.assertEqual([x['movie']['id'] for x in got['rank']['items']], [3, 4])


if __name__ == '__main__':
    unittest.main()
