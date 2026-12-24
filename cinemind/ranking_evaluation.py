"""Chronological, full-candidate MovieLens benchmark for portfolio experiments.

No raw ratings or per-user results are written to the aggregate report. Rankers
see only a fold's history and release-independent genre metadata, not labels.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import log2
from pathlib import Path
from typing import Callable

from .collaborative import ItemCollaborative, MIN_SUPPORT, SHRINKAGE
from .matrix_factorization import MatrixFactorization, MFConfig, FOLD_IN_REGULARIZATION
from .hybrid import HybridScorer, CHANNELS, WEIGHT_GRID, EDGE_LIMIT
from .learning_to_rank import PairwiseTrainer, learned_ranker, feature_vector, dot


@dataclass(frozen=True)
class Rating:
    user: int
    movie: int
    stars: float
    timestamp: int


@dataclass(frozen=True)
class Dataset:
    genres: dict[int, tuple[str, ...]]
    ratings: tuple[Rating, ...]
    tmdb_ids: dict[int, int]
    hashes: dict[str, str]


def load_dataset(directory: Path) -> Dataset:
    """Read the official ml-latest-small CSV layout; fail on invalid IDs/rows."""
    hashes = {name: sha256((directory / name).read_bytes()).hexdigest()
              for name in ('movies.csv', 'ratings.csv', 'links.csv')}
    with (directory / 'movies.csv').open(encoding='utf-8', newline='') as f:
        genres = {}
        for row in csv.DictReader(f):
            movie = int(row['movieId'])
            if movie <= 0 or movie in genres:
                raise ValueError('Invalid or repeated movie ID')
            genres[movie] = tuple(sorted(set(row['genres'].split('|')) - {'(no genres listed)', ''}))
    with (directory / 'ratings.csv').open(encoding='utf-8', newline='') as f:
        ratings = []
        seen = set()
        for row in csv.DictReader(f):
            r = Rating(int(row['userId']), int(row['movieId']), float(row['rating']), int(row['timestamp']))
            key = (r.user, r.movie)
            if (r.user <= 0 or r.movie not in genres or r.timestamp < 0 or
                    r.stars not in {i / 2 for i in range(1, 11)} or key in seen):
                raise ValueError('Invalid or repeated rating')
            seen.add(key)
            ratings.append(r)
    with (directory / 'links.csv').open(encoding='utf-8', newline='') as f:
        tmdb_ids = {}
        for row in csv.DictReader(f):
            movie = int(row['movieId'])
            if movie not in genres or movie in tmdb_ids:
                raise ValueError('Invalid or repeated link')
            if row['tmdbId']:
                provider_id = int(row['tmdbId'])
                if provider_id <= 0:
                    raise ValueError('Invalid TMDB ID')
                tmdb_ids[movie] = provider_id
    if not genres or not ratings:
        raise ValueError('Empty dataset')
    return Dataset(genres, tuple(ratings), tmdb_ids, hashes)


@dataclass(frozen=True)
class TemporalSplit:
    train: tuple[Rating, ...]
    validation: tuple[Rating, ...]
    test: tuple[Rating, ...]
    validation_start: int
    test_start: int


def temporal_split(ratings: tuple[Rating, ...]) -> TemporalSplit:
    """Global ~70/15/15 split; keep all ties on one side of a time boundary."""
    times = sorted(r.timestamp for r in ratings)
    if len(times) < 3:
        raise ValueError('At least three ratings required')
    a, b = times[int(len(times) * .70)], times[int(len(times) * .85)]
    train = tuple(r for r in ratings if r.timestamp < a)
    validation = tuple(r for r in ratings if a <= r.timestamp < b)
    test = tuple(r for r in ratings if r.timestamp >= b)
    if not train or not validation or not test:
        raise ValueError('Need three nonempty, strictly chronological folds')
    return TemporalSplit(train, validation, test, a, b)


@dataclass(frozen=True)
class Case:
    user: int
    history: tuple[Rating, ...]
    relevant: frozenset[int]


@dataclass(frozen=True)
class Fold:
    history: tuple[Rating, ...]
    candidates: frozenset[int]
    cases: tuple[Case, ...]
    heldout_users: int
    heldout_positives: int
    eligible_positives: int


def make_fold(history: tuple[Rating, ...], heldout: tuple[Rating, ...],
              min_history: int = 5, positive: float = 4.0) -> Fold:
    if not history or not heldout or max(r.timestamp for r in history) >= min(r.timestamp for r in heldout):
        raise ValueError('History must precede all held-out ratings')
    histories = defaultdict(list)
    for r in history:
        histories[r.user].append(r)
    candidates = frozenset(r.movie for r in history)
    relevant = defaultdict(set)
    for r in heldout:
        if r.stars >= positive:
            relevant[r.user].add(r.movie)
    cases = []
    for user, positives in sorted(relevant.items()):
        user_history = tuple(histories[user])
        if len(user_history) < min_history:
            continue
        eligible = (positives & candidates) - {r.movie for r in user_history}
        if eligible:
            cases.append(Case(user, user_history, frozenset(eligible)))
    return Fold(history, candidates, tuple(cases), len({r.user for r in heldout}),
                sum(map(len, relevant.values())), sum(len(c.relevant) for c in cases))


def ranking_metrics(ranked: list[int], relevant: frozenset[int], k: int) -> dict[str, float]:
    """Binary relevance; NDCG uses an ideal ranking with up to k positives."""
    if k < 1 or not relevant or len(ranked) != len(set(ranked)):
        raise ValueError('Require positive k, nonempty relevance and unique results')
    hits = [i for i, movie in enumerate(ranked[:k], 1) if movie in relevant]
    ideal = sum(1 / log2(i + 1) for i in range(1, min(k, len(relevant)) + 1))
    return {'precision': len(hits) / k, 'recall': len(hits) / len(relevant),
            'ndcg': sum(1 / log2(i + 1) for i in hits) / ideal,
            'mrr': 1 / hits[0] if hits else 0.0, 'hit_rate': float(bool(hits))}


# Ranker input deliberately excludes the Case and its future relevance labels.
Ranker = Callable[[int, tuple[Rating, ...], int], list[int]]


def popularity_ranker(training: tuple[Rating, ...], candidates: frozenset[int]) -> Ranker:
    counts = Counter(r.movie for r in training)
    order = sorted(candidates, key=lambda movie: (-counts[movie], movie))

    def rank(user: int, history: tuple[Rating, ...], k: int) -> list[int]:
        seen = {r.movie for r in history}
        return [movie for movie in order if movie not in seen][:k]

    return rank


def genre_ranker(training: tuple[Rating, ...], candidates: frozenset[int],
                 genres: dict[int, tuple[str, ...]]) -> Ranker:
    """Simple signed genre affinity baseline; neither TF-IDF nor a learned model."""
    counts = Counter(r.movie for r in training)

    def rank(user: int, history: tuple[Rating, ...], k: int) -> list[int]:
        seen = {r.movie for r in history}
        affinity = Counter()
        weights = Counter()
        for r in history:
            for genre in genres[r.movie]:
                affinity[genre] += r.stars - 3.0
                weights[genre] += 1
        profile = {genre: affinity[genre] / count for genre, count in weights.items()}

        def score(movie: int):
            tags = genres[movie]
            return sum(profile.get(tag, 0.0) for tag in tags) / len(tags) if tags else 0.0

        return sorted(candidates - seen, key=lambda movie: (-score(movie), -counts[movie], movie))[:k]

    return rank


def evaluate_ranker(fold: Fold, rank: Ranker, k: int) -> dict:
    if not fold.cases or k < 1:
        raise ValueError('Require an eligible evaluation cohort and positive k')
    totals = Counter()
    recommended = set()
    for case in fold.cases:
        ranked = rank(case.user, case.history, k)
        available = fold.candidates - {r.movie for r in case.history}
        if len(ranked) != min(k, len(available)) or not set(ranked) <= available:
            raise ValueError('Ranker must return top-k unseen training-catalog items')
        totals.update(ranking_metrics(ranked, case.relevant, k))
        recommended.update(ranked)
    return {'mean_metrics': {name: value / len(fold.cases) for name, value in totals.items()},
            'catalog_coverage': len(recommended) / len(fold.candidates)}


def calibrate_hybrid(train: tuple[Rating, ...], validation: tuple[Rating, ...], genres, k: int = 10,
                     pairwise_trainer: PairwiseTrainer | None = None) -> dict:
    """Three rolling, disjoint label windows strictly before the final test.

    Each model is fitted using only ratings preceding its own window. Compute
    the per-query feature table once; compare all fixed weights on it. Test
    labels cannot enter this function through the benchmark or exporter.
    """
    if not train or not validation or max(r.timestamp for r in train) >= min(r.timestamp for r in validation):
        raise ValueError('Need strictly chronological pre-test data')
    times = sorted(r.timestamp for r in train)
    cuts = sorted(set((times[int(len(times) * 4 / 7)], times[int(len(times) * 5.5 / 7)],
                       min(r.timestamp for r in validation), max(r.timestamp for r in validation) + 1)))
    pretest = train + validation
    totals = [0.0] * len(WEIGHT_GRID)
    queries = 0
    windows = []
    for start, end in zip(cuts, cuts[1:]):
        history = tuple(r for r in pretest if r.timestamp < start)
        labels = tuple(r for r in pretest if start <= r.timestamp < end)
        if not history or not labels:
            continue
        fold = make_fold(history, labels)
        windows.append({'label_start': start, 'label_end_exclusive': end, 'history_ratings': len(history),
                        'heldout_ratings': len(labels), 'evaluated_users': len(fold.cases)})
        if not fold.cases:
            continue
        item = ItemCollaborative(history, fold.candidates)
        matrix = MatrixFactorization(history, fold.candidates)
        scorer = HybridScorer(history, fold.candidates, genres, item, matrix)
        for case in fold.cases:
            unseen, features = scorer.features(case.history)
            if pairwise_trainer is not None:
                pairwise_trainer.add_query(unseen, features, case.relevant, last_window=(end == cuts[-1]))
            for i, weights in enumerate(WEIGHT_GRID):
                ranked = scorer.rank_features(unseen, features, weights, k)
                totals[i] += ranking_metrics(ranked, case.relevant, k)['ndcg']
            queries += 1
    if not queries:
        raise ValueError('No eligible pre-test tuning queries')
    means = [total / queries for total in totals]
    selected = max(range(len(means)), key=lambda i: (means[i], -i))
    return {'protocol': 'rolling-pretest-v1', 'k': k, 'channels': list(CHANNELS), 'queries': queries,
            'windows': windows, 'selected_weights': dict(zip(CHANNELS, WEIGHT_GRID[selected])),
            'selected_mean_ndcg': means[selected],
            'trials': [{'weights': dict(zip(CHANNELS, weights)), 'mean_ndcg': score}
                       for weights, score in zip(WEIGHT_GRID, means)]}


def train_ranker(trainer: PairwiseTrainer, k: int = 10) -> dict:
    """Diagnose an earlier-window head on the last pre-test window, then refit.

    Neither the diagnostic nor the final coefficients access final-test labels.
    The diagnostic is not used to select hyperparameters.
    """
    from heapq import nsmallest
    diagnostic = None
    if trainer.earlier_queries and trainer.holdout:
        earlier = trainer.fit(earlier_only=True)
        sums = Counter()
        pop_sums = Counter()
        for unseen, features, relevant in trainer.holdout:
            pop = features['popularity']
            personalized = any(features.get(c) for c in CHANNELS[:-1])
            scores = {m: dot(earlier['coefficients'], feature_vector(features, m)) if personalized else pop[m]
                      for m in unseen}
            rank = nsmallest(k, unseen, key=lambda m: (-scores[m], -pop[m], m))
            baseline = nsmallest(k, unseen, key=lambda m: (-pop[m], m))
            sums.update(ranking_metrics(rank, relevant, k))
            pop_sums.update(ranking_metrics(baseline, relevant, k))
        diagnostic = {'training_queries': earlier['training_queries'], 'training_pairs': earlier['training_pairs'],
                      'validation_queries': len(trainer.holdout), 'k': k,
                      'mean_metrics': {name: v / len(trainer.holdout) for name, v in sums.items()},
                      'popularity_metrics': {name: v / len(trainer.holdout) for name, v in pop_sums.items()}}
    return {**trainer.fit(), 'earlier_window_diagnostic': diagnostic}


def benchmark(dataset: Dataset, k: int = 10) -> dict:
    split = temporal_split(dataset.ratings)
    trainer = PairwiseTrainer()
    calibration = calibrate_hybrid(split.train, split.validation, dataset.genres, k, trainer)
    learned = train_ranker(trainer, k)
    weights = tuple(calibration['selected_weights'][channel] for channel in CHANNELS)
    results = {}
    for name, history, labels in [('validation', split.train, split.validation),
                                  ('test', split.train + split.validation, split.test)]:
        fold = make_fold(history, labels)
        collaborative = ItemCollaborative(history, fold.candidates)
        factorization = MatrixFactorization(history, fold.candidates)
        hybrid = HybridScorer(history, fold.candidates, dataset.genres, collaborative, factorization)
        results[name] = {'history_ratings': len(history), 'heldout_ratings': len(labels),
                         'candidate_movies': len(fold.candidates), 'heldout_users': fold.heldout_users,
                         'evaluated_users': len(fold.cases), 'heldout_positives': fold.heldout_positives,
                         'eligible_positives': fold.eligible_positives,
                         'models': {'popularity': evaluate_ranker(fold, popularity_ranker(history, fold.candidates), k),
                                    'genre_affinity': evaluate_ranker(fold, genre_ranker(history, fold.candidates,
                                                                                         dataset.genres), k),
                                    'item_collaborative': evaluate_ranker(fold, collaborative.rank, k),
                                    'matrix_factorization': evaluate_ranker(fold, factorization.rank, k),
                                    'matrix_fold_in': evaluate_ranker(fold, factorization.rank_fold_in, k),
                                    'hybrid': evaluate_ranker(fold, hybrid.ranker(weights), k)},
                         'matrix_training_rmse': {'initial': factorization.initial_rmse, 'final': factorization.final_rmse}}
        # The validation window supplied training labels, so report learned
        # ranking only on the final, untouched test fold.
        if name == 'test':
            results[name]['models']['learning_to_rank'] = evaluate_ranker(fold, learned_ranker(hybrid, learned), k)
    return {'protocol': 'global-temporal-v1', 'dataset': 'ml-latest-small development snapshot',
            'file_sha256': dataset.hashes, 'ratings': len(dataset.ratings), 'movies': len(dataset.genres),
            'movies_with_tmdb_link': len(dataset.tmdb_ids), 'users': len({r.user for r in dataset.ratings}),
            'k': k, 'positive_rating_at_least': 4.0, 'minimum_history_ratings': 5,
            'collaborative_parameters': {'minimum_pair_support': MIN_SUPPORT, 'shrinkage': SHRINKAGE},
            'matrix_parameters': {**asdict(MFConfig()), 'fold_in_regularization': FOLD_IN_REGULARIZATION},
            'hybrid_calibration': calibration, 'hybrid_edge_limit': EDGE_LIMIT, 'learning_to_rank': learned,
            'validation_start_utc': datetime.fromtimestamp(split.validation_start, timezone.utc).isoformat(),
            'test_start_utc': datetime.fromtimestamp(split.test_start, timezone.utc).isoformat(),
            'folds': results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, required=True, help='Extracted MovieLens development dataset')
    parser.add_argument('--output', type=Path, required=True, help='Aggregate JSON report (no raw ratings)')
    parser.add_argument('--origin', default='local CSV input', help='Archive or immutable mirror source description')
    parser.add_argument('--k', type=int, default=10, choices=range(1, 101))
    args = parser.parse_args()
    report = benchmark(load_dataset(args.dataset), args.k)
    report['source'] = args.origin
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result = json.dumps(report, indent=2, sort_keys=True)
    args.output.write_text(result + '\n', encoding='utf-8')
    print(result)


if __name__ == '__main__':
    main()
