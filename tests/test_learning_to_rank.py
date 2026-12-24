import json
from pathlib import Path
import shutil
import subprocess
import unittest

from cinemind.learning_to_rank import FEATURES, CONFIG, PairwiseTrainer, feature_vector, score, learned_ranker
from cinemind.ranking_evaluation import Rating, Dataset, benchmark, temporal_split, calibrate_hybrid, train_ranker


class LearningToRankTests(unittest.TestCase):
    def setUp(self):
        self.features = {'content': {1: 1., 2: 0., 3: .8}, 'collaborative': {1: 1., 2: 0.},
                         'matrix': {1: .7, 3: .2}, 'popularity': {1: .2, 2: .7, 3: .4}}

    def test_missing_features_distinct_from_observed_neutral(self):
        self.assertEqual(feature_vector({}, 1), (0.,) * 6)
        self.assertEqual(feature_vector({'collaborative': {1: .5}}, 1), (0., 0., 0., 0., 1., 0.))
        self.assertEqual(feature_vector({'matrix': {1: .5}}, 1), (0., 0., 0., 0., 0., 1.))

    def test_objective_decreases_and_training_is_deterministic(self):
        def fit():
            trainer = PairwiseTrainer()
            for _ in range(3):
                trainer.add_query({1, 2, 3}, self.features, {1})
            return trainer.fit()
        model = fit()
        self.assertEqual(model, fit())
        self.assertEqual(model['features'], list(FEATURES))
        self.assertEqual(model['training_queries'], 3)
        self.assertEqual(model['training_pairs'], 6)
        self.assertLess(model['final_objective'], model['initial_objective'])
        self.assertGreater(score(self.features, 1, model['coefficients']), score(self.features, 2, model['coefficients']))
        self.assertGreater(score(self.features, 1, model['coefficients']), score(self.features, 3, model['coefficients']))

    def test_bounded_pairs_skip_impossible_contrasts(self):
        trainer = PairwiseTrainer()
        trainer.add_query({1, 2}, self.features, {1, 2})
        with self.assertRaises(ValueError):
            trainer.fit()
        universe = set(range(1000))
        trainer.add_query(universe, {'popularity': {i: i / 1000 for i in universe}}, set(range(500)))
        self.assertEqual(len(trainer.queries[0]), CONFIG['positive_limit'] * CONFIG['random_negatives'])

    def test_cold_start_ignores_learned_popularity_coefficient(self):
        self.assertEqual(score({'popularity': {1: .7}}, 1, [0, 0, 0, -1, 0, 0]), .7)
        with self.assertRaises(ValueError):
            score(self.features, 1, [float('nan')] * 6)

    def test_full_temporal_benchmark_freezes_train_before_final_test(self):
        rows = tuple(Rating(user, (day + user*5) % 30 + 1, 4 + (user+day)%2, day)
                     for day in range(1, 25) for user in range(1, 7))
        genres = {movie: ('Action',) if movie % 2 else ('Drama',) for movie in range(1,31)}
        split = temporal_split(rows)
        trainer = PairwiseTrainer()
        calibration = calibrate_hybrid(split.train, split.validation, genres, 3, trainer)
        expected = train_ranker(trainer, 3)
        report = benchmark(Dataset(genres, rows, {}, {}), 3)
        self.assertEqual(report['learning_to_rank'], expected)
        self.assertTrue(all(w >= 0 for w in expected['coefficients'][:4]))
        self.assertGreater(expected['earlier_window_diagnostic']['validation_queries'],0)
        self.assertEqual(calibration['windows'][-1]['label_end_exclusive'], max(r.timestamp for r in split.validation)+1)
        self.assertNotIn('learning_to_rank', report['folds']['validation']['models'])
        self.assertIn('learning_to_rank', report['folds']['test']['models'])
        # Only test stars change. This must not affect the learned parameters.
        altered = split.train + split.validation + tuple(Rating(r.user, r.movie, 4., r.timestamp) for r in split.test)
        self.assertEqual(benchmark(Dataset(genres, altered, {}, {}), 3)['learning_to_rank'], expected)

    @unittest.skipUnless(shutil.which('node'), 'Node needed for browser parity')
    def test_browser_feature_and_score_parity(self):
        weights = [.3, .7, -.2, .1, -.1, .25]
        script = """import {featureVector,learnedScore} from './web/learning_to_rank.mjs';import {readFileSync} from 'node:fs';const d=JSON.parse(readFileSync(0,'utf8'));const f=Object.fromEntries(Object.entries(d.features).map(([c,v])=>[c,new Map(Object.entries(v).map(([k,v])=>[Number(k),v]))]));console.log(JSON.stringify([1,2,3].map(id=>[featureVector(f,id),learnedScore(f,id,d.weights)])));"""
        result = subprocess.run(['node','--input-type=module','-e',script], input=json.dumps({'features':self.features,'weights':weights}),
                                cwd=Path(__file__).resolve().parents[1], text=True, capture_output=True, check=True)
        for movie, (vector, value) in enumerate(json.loads(result.stdout),1):
            for a,b in zip(vector, feature_vector(self.features,movie)):
                self.assertAlmostEqual(a,b)
            self.assertAlmostEqual(value, score(self.features,movie,weights))


if __name__ == '__main__':
    unittest.main()
