import math
from pathlib import Path
import tempfile
import unittest

from cinemind.ranking_evaluation import (
    Rating, evaluate_ranker, genre_ranker, load_dataset, make_fold,
    popularity_ranker, ranking_metrics, temporal_split,
)


class RankingEvaluationTests(unittest.TestCase):
    def test_split_groups_timestamp_ties_and_prevents_future_leakage(self):
        data = tuple(Rating(1, i + 1, 4, timestamp) for i, timestamp in enumerate(
            [1, 2, 3, 4, 5, 6, 7, 7, 8, 9, 10, 11, 12, 12, 13, 14, 15, 15, 16, 17]))
        split = temporal_split(data)
        self.assertEqual(len(data), len(split.train + split.validation + split.test))
        self.assertLess(max(r.timestamp for r in split.train), min(r.timestamp for r in split.validation))
        self.assertLess(max(r.timestamp for r in split.validation), min(r.timestamp for r in split.test))
        self.assertEqual(split, temporal_split(data))

    def test_same_timestamp_cannot_create_three_folds(self):
        with self.assertRaises(ValueError):
            temporal_split(tuple(Rating(1, i, 4, 1) for i in range(10)))

    def setUp(self):
        self.history = tuple(Rating(1, movie, 5, 1) for movie in range(1, 6)) + (
            Rating(2, 6, 4, 1), Rating(2, 7, 4, 1), Rating(3, 7, 4, 1), Rating(2, 8, 5, 1))
        self.heldout = (Rating(1, 6, 5, 2), Rating(1, 8, 2, 2), Rating(1, 99, 5, 2),
                        Rating(4, 7, 5, 2))
        self.fold = make_fold(self.history, self.heldout)

    def test_cohort_excludes_cold_users_and_unknown_movies(self):
        self.assertEqual(len(self.fold.cases), 1)
        self.assertEqual(self.fold.cases[0].relevant, {6})
        self.assertEqual(self.fold.heldout_users, 2)
        self.assertEqual(self.fold.heldout_positives, 3)
        self.assertEqual(self.fold.eligible_positives, 1)
        self.assertNotIn(99, self.fold.candidates)

    def test_fold_rejects_overlapping_timeline(self):
        with self.assertRaises(ValueError):
            make_fold(self.heldout, self.history)

    def test_rank_metrics_known_result(self):
        m = ranking_metrics([9, 6, 7], frozenset({6, 8}), 3)
        self.assertAlmostEqual(m['precision'], 1 / 3)
        self.assertAlmostEqual(m['recall'], .5)
        self.assertAlmostEqual(m['mrr'], .5)
        self.assertAlmostEqual(m['ndcg'], (1 / math.log2(3)) / (1 + 1 / math.log2(3)))
        self.assertEqual(m['hit_rate'], 1)
        self.assertEqual(ranking_metrics([7], frozenset({6}), 1)['ndcg'], 0)

    def test_duplicate_and_seen_items_rejected(self):
        with self.assertRaises(ValueError):
            ranking_metrics([6, 6], frozenset({6}), 2)
        with self.assertRaises(ValueError):
            evaluate_ranker(self.fold, lambda u, h, k: [1, 6], 2)
        with self.assertRaises(ValueError):
            evaluate_ranker(self.fold, lambda u, h, k: [99, 6], 2)
        with self.assertRaises(ValueError):
            evaluate_ranker(self.fold, lambda u, h, k: [6], 2)

    def test_baselines_deterministic_and_evaluated_on_same_candidates(self):
        p = popularity_ranker(self.history, self.fold.candidates)
        genres = {movie: ('Sci-Fi',) if movie <= 6 else ('Drama',) for movie in range(1, 9)}
        g = genre_ranker(self.history, self.fold.candidates, genres)
        case = self.fold.cases[0]
        self.assertEqual(p(case.user, case.history, 2), [7, 6])
        self.assertEqual(g(case.user, case.history, 2), [6, 7])
        self.assertEqual(evaluate_ranker(self.fold, p, 1)['mean_metrics']['recall'], 0)
        self.assertEqual(evaluate_ranker(self.fold, g, 1)['mean_metrics']['recall'], 1)
        self.assertEqual(evaluate_ranker(self.fold, g, 1)['catalog_coverage'], 1 / 8)

    def test_csv_parsing_and_fingerprint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'movies.csv').write_text('movieId,title,genres\n1,"Title, The",Drama|Comedy\n2,Other,(no genres listed)\n', encoding='utf-8')
            (root / 'links.csv').write_text('movieId,imdbId,tmdbId\n1,0000001,12\n2,0000002,\n', encoding='utf-8')
            (root / 'ratings.csv').write_text('userId,movieId,rating,timestamp\n1,1,4.5,100\n1,2,2,101\n', encoding='utf-8')
            data = load_dataset(root)
            self.assertEqual(data.tmdb_ids, {1: 12})
            self.assertEqual(data.genres, {1: ('Comedy', 'Drama'), 2: ()})
            self.assertEqual(data.ratings[0].stars, 4.5)
            self.assertEqual(len(data.hashes['ratings.csv']), 64)
            (root / 'ratings.csv').write_text('userId,movieId,rating,timestamp\n1,1,4.5,100\n1,1,2,101\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                load_dataset(root)


if __name__ == '__main__':
    unittest.main()
