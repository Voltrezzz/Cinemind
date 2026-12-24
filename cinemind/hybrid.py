"""Availability-aware fusion of four independently computed ranking signals.

Historical content is genre cosine (MovieLens has no plot text); the public
browser uses the existing sparse plot/genre TF-IDF cosine instead. Fusion,
normalization, signed feedback and missing-value policy match across runtimes.
"""
from collections import Counter
from heapq import nsmallest
from math import isfinite, log1p, sqrt

from .matrix_factorization import fold_in, MIN_PUBLIC_RATINGS, FOLD_IN_REGULARIZATION, dot

METHOD = 'validation-weighted-hybrid-v1'
CHANNELS = ('content', 'collaborative', 'matrix', 'popularity')
EDGE_LIMIT = 64
# Fixed, positive weights, declared before scoring any validation/test queries.
WEIGHT_GRID = (
    (.15, .60, .10, .15), (.25, .50, .10, .15), (.15, .45, .10, .30),
    (.15, .45, .25, .15), (.40, .35, .10, .15), (.25, .35, .15, .25),
    (.10, .75, .05, .10),
)


def signed_normalize(scores):
    """Preserve sign; no evidence is neutral rather than an invented score."""
    maximum = max((abs(value) for value in scores.values()), default=0.0)
    if not maximum:
        return {}
    return {movie: .5 + .5 * value / maximum for movie, value in scores.items()}


def percentiles(scores):
    """Tie-aware ascending midrank percentile (single/constant signal abstains)."""
    order = sorted(scores, key=lambda movie: (scores[movie], movie))
    if len(order) < 2 or scores[order[0]] == scores[order[-1]]:
        return {}
    result = {}
    start = 0
    while start < len(order):
        end = start + 1
        while end < len(order) and scores[order[start]] == scores[order[end]]:
            end += 1
        rank = (start + end - 1) / 2 / (len(order) - 1)
        for movie in order[start:end]:
            result[movie] = rank
        start = end
    return result


def fuse(features, weights, candidates, popularity):
    """Return candidate scores; inactive channels abstain globally, missing
    candidate-specific evidence contributes neutral .5. No unseen item drops.
    """
    if len(weights) != len(CHANNELS) or any(not isfinite(w) or w < 0 for w in weights) or abs(sum(weights) - 1) > 1e-9:
        raise ValueError('Require nonnegative normalized weights')
    active = [(channel, weight) for channel, weight in zip(CHANNELS, weights) if features.get(channel) and weight]
    total = sum(weight for _, weight in active)
    if not total:
        return {movie: popularity.get(movie, 0.0) for movie in candidates}
    return {movie: sum(weight * features[channel].get(movie, .5) for channel, weight in active) / total
            for movie in candidates}


class HybridScorer:
    def __init__(self, history, candidates, genres, collaborative, matrix):
        self.candidates = candidates
        self.collaborative = collaborative
        self.matrix = matrix
        counts = Counter(r.movie for r in history)
        maximum = max(counts.values(), default=0)
        self.popularity = {movie: log1p(counts[movie]) / log1p(maximum) if maximum else 0.
                           for movie in candidates}
        self.counts = counts
        self.genres = {movie: {tag: 1 / sqrt(len(genres[movie])) for tag in genres[movie]}
                       for movie in candidates}
        self.supported_items = {movie: params for movie, params in matrix.item_parameters.items()
                                if matrix.counts[movie] >= MIN_PUBLIC_RATINGS}

    def features(self, history):
        unseen = self.candidates - {rating.movie for rating in history}
        profile = Counter()
        collaborative = Counter()
        for rating in history:
            weight = (rating.stars - 3) / 2
            if not weight:
                continue
            for tag, value in self.genres.get(rating.movie, {}).items():
                profile[tag] += weight * value
            for edge in self.collaborative.associations(rating.movie)[:EDGE_LIMIT]:
                if edge.movie_id in unseen:
                    collaborative[edge.movie_id] += weight * edge.score
        content = {movie: sum(profile[tag] * value for tag, value in self.genres[movie].items())
                   for movie in unseen} if profile else {}
        fitted = fold_in(((r.movie, r.stars) for r in history), self.supported_items,
                         self.matrix.mean, self.matrix.config.factors, FOLD_IN_REGULARIZATION)
        matrix = {}
        if fitted:
            bias, vector, _ = fitted
            matrix = {movie: self.matrix.mean + bias + self.supported_items[movie][0] +
                      dot(vector, self.supported_items[movie][1]) for movie in unseen if movie in self.supported_items}
        return unseen, {'content': signed_normalize(content), 'collaborative': signed_normalize(collaborative),
                        'matrix': percentiles(matrix), 'popularity': {movie: self.popularity[movie] for movie in unseen}}

    def rank_features(self, unseen, features, weights, k):
        scores = fuse(features, weights, unseen, self.popularity)
        return nsmallest(k, unseen, key=lambda movie: (-scores[movie], -self.counts[movie], movie))

    def ranker(self, weights):
        def rank(user, history, k):
            unseen, features = self.features(history)
            return self.rank_features(unseen, features, weights, k)
        return rank
