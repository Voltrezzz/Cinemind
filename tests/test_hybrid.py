import json
from pathlib import Path
import shutil
import subprocess
import unittest

from cinemind.hybrid import CHANNELS, WEIGHT_GRID, signed_normalize, percentiles, fuse
from cinemind.ranking_evaluation import Rating, calibrate_hybrid


class HybridTests(unittest.TestCase):
    def test_signed_and_percentile_normalization(self):
        self.assertEqual(signed_normalize({1: -2., 2: 0., 3: 2.}), {1: 0., 2: .5, 3: 1.})
        self.assertEqual(signed_normalize({1: 0.}), {})
        self.assertEqual(percentiles({1: 9., 2: 10., 3: 10., 4: 15.}), {1: 0., 2: .5, 3: .5, 4: 1.})
        self.assertEqual(percentiles({1: 1., 2: 1.}), {})

    def test_global_abstention_and_candidate_neutrality(self):
        weights = (.25, .50, .10, .15)
        features = {'content': {1: 1., 2: 0., 3: .5}, 'collaborative': {1: .8, 2: .2},
                    'matrix': {}, 'popularity': {1: .2, 2: .9, 3: .8}}
        scores = fuse(features, weights, {1, 2, 3}, features['popularity'])
        self.assertAlmostEqual(scores[1], (.25 + .5*.8 + .15*.2)/.9)
        self.assertAlmostEqual(scores[3], (.25*.5 + .5*.5 + .15*.8)/.9)
        self.assertEqual(set(scores), {1, 2, 3})
        self.assertGreater(scores[1], scores[2])
        cold = fuse({'popularity': features['popularity']}, weights, {1, 2, 3}, features['popularity'])
        for movie, score in cold.items():
            self.assertAlmostEqual(score, features['popularity'][movie])
        with self.assertRaises(ValueError):
            fuse(features, (float('nan'), .5, .1, .15), {1}, {})

    def test_calibration_uses_only_pretest_rolling_windows(self):
        rows = tuple(Rating(user, (day + user*5) % 24 + 1, 4 + (user+day)%2, day)
                     for day in range(1, 21) for user in range(1, 7))
        train = tuple(r for r in rows if r.timestamp < 15)
        validation = tuple(r for r in rows if 15 <= r.timestamp < 19)
        genres = {movie: ('Action',) if movie % 2 else ('Drama',) for movie in range(1,25)}
        result = calibrate_hybrid(train, validation, genres, 3)
        self.assertEqual(len(result['windows']), 3)
        self.assertGreater(result['queries'], 0)
        self.assertEqual(result['queries'], sum(window['evaluated_users'] for window in result['windows']))
        self.assertEqual(result['windows'][-1]['label_end_exclusive'], 19)
        self.assertEqual(len(result['trials']), len(WEIGHT_GRID))
        self.assertEqual(result['selected_mean_ndcg'],max(t['mean_ndcg'] for t in result['trials']))
        self.assertAlmostEqual(sum(result['selected_weights'].values()),1)
        self.assertEqual(result,calibrate_hybrid(train,validation,genres,3))
        with self.assertRaises(ValueError):
            calibrate_hybrid(train, train, genres, 3)

    @unittest.skipUnless(shutil.which('node'), 'Node needed for browser parity')
    def test_browser_fusion_parity(self):
        scores = {'content': {1: .8, 2: .1, 3: .3}, 'collaborative': {1: 1., 2: 0.},
                  'matrix': {1: .3, 3: .6}, 'popularity': {1: .2, 2: .7, 3: .4}}
        weights = dict(zip(CHANNELS,WEIGHT_GRID[0]))
        expected=fuse(scores,WEIGHT_GRID[0],{1,2,3},scores['popularity'])
        script="""import {fuseFeatures} from './web/hybrid.mjs';import {readFileSync} from 'node:fs';let d=JSON.parse(readFileSync(0,'utf8'));let features=Object.fromEntries(Object.entries(d.scores).map(([c,v])=>[c,new Map(Object.entries(v).map(([k,v])=>[Number(k),v]))]));console.log(JSON.stringify(Object.fromEntries(fuseFeatures(features,d.weights,[1,2,3]).scores)));"""
        response=subprocess.run(['node','--input-type=module','-e',script],input=json.dumps({'scores':scores,'weights':weights}),
                                cwd=Path(__file__).resolve().parents[1],text=True,capture_output=True,check=True)
        for movie,value in json.loads(response.stdout).items():
            self.assertAlmostEqual(value,expected[int(movie)])


if __name__ == '__main__':
    unittest.main()
