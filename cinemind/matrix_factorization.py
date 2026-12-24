"""Biased explicit-rating matrix factorization, trained with seeded SGD.

The sparse observed ratings are the training examples: missing ratings are
never filled with zeros. Item factors can support a new viewer via ridge
regression (fold-in) without exposing or retraining historical user factors.
"""
from collections import Counter
from dataclasses import dataclass
from heapq import nsmallest
from math import isfinite, sqrt
import random
from typing import Iterable

from .collaborative import Interaction


METHOD = 'biased-mf-sgd-v1'
FOLD_IN_REGULARIZATION = 1.0
MIN_PUBLIC_RATINGS = 10
MIN_PROFILE_RATINGS = 2


@dataclass(frozen=True)
class MFConfig:
    factors: int = 16
    epochs: int = 15
    learning_rate: float = .015
    regularization: float = .04
    seed: int = 42

    def __post_init__(self):
        if not (1 <= self.factors <= 64 and 1 <= self.epochs <= 100 and
                0 < self.learning_rate <= .1 and 0 < self.regularization <= 1):
            raise ValueError('Invalid factorization configuration')


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def solve_spd(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Cholesky factorization followed by forward/back substitution."""
    size = len(rhs)
    lower = [[0.0] * size for _ in range(size)]
    for i in range(size):
        for j in range(i + 1):
            value = matrix[i][j] - sum(lower[i][k] * lower[j][k] for k in range(j))
            lower[i][j] = sqrt(value) if i == j else value / lower[j][j]
    y = [0.0] * size
    for i in range(size):
        y[i] = (rhs[i] - sum(lower[i][j] * y[j] for j in range(i))) / lower[i][i]
    solution = [0.0] * size
    for i in range(size - 1, -1, -1):
        solution[i] = (y[i] - sum(lower[j][i] * solution[j] for j in range(i + 1, size))) / lower[i][i]
    return solution


def fold_in(ratings: Iterable[tuple[int, float]], items: dict[int, tuple[float, list[float]]],
            mean: float, factors: int, regularization: float = FOLD_IN_REGULARIZATION,
            minimum: int = MIN_PROFILE_RATINGS) -> tuple[float, list[float], int] | None:
    """Fit a new user intercept and vector against frozen item factors."""
    if not isfinite(regularization) or regularization <= 0:
        raise ValueError('Fold-in regularization must be positive')
    size = factors + 1
    matrix = [[regularization if i == j else 0.0 for j in range(size)] for i in range(size)]
    rhs = [0.0] * size
    matched = 0
    seen = set()
    for movie, stars in ratings:
        if movie not in items or movie in seen or not isfinite(stars) or not .5 <= stars <= 5:
            continue
        seen.add(movie)
        bias, vector = items[movie]
        x = [1.0, *vector]
        target = stars - mean - bias
        for i in range(size):
            rhs[i] += x[i] * target
            for j in range(size):
                matrix[i][j] += x[i] * x[j]
        matched += 1
    if matched < minimum:
        return None
    solution = solve_spd(matrix, rhs)
    return solution[0], solution[1:], matched


class MatrixFactorization:
    def __init__(self, ratings: Iterable[Interaction], candidates: frozenset[int], config: MFConfig = MFConfig()):
        rows = sorted((r for r in ratings if r.movie in candidates), key=lambda r: (r.user, r.movie))
        if not rows or any(not isfinite(r.stars) or not .5 <= r.stars <= 5 for r in rows):
            raise ValueError('Require valid historical ratings')
        self.config = config
        self.candidates = candidates
        self.counts = Counter(r.movie for r in rows)
        self.mean = sum(r.stars for r in rows) / len(rows)
        rng = random.Random(config.seed)
        users = sorted({r.user for r in rows})
        movies = sorted(self.counts)
        self.users = {user: [rng.uniform(-.05, .05) for _ in range(config.factors)] for user in users}
        self.items = {movie: [rng.uniform(-.05, .05) for _ in range(config.factors)] for movie in movies}
        self.user_bias = dict.fromkeys(users, 0.0)
        self.item_bias = dict.fromkeys(movies, 0.0)
        self.initial_rmse = self._rmse(rows)
        lr, reg = config.learning_rate, config.regularization
        # Hold references to dense latent rows; the input is still sparse.
        for _ in range(config.epochs):
            rng.shuffle(rows)
            for r in rows:
                p, q = self.users[r.user], self.items[r.movie]
                bu, bi = self.user_bias[r.user], self.item_bias[r.movie]
                error = r.stars - self.mean - bu - bi - dot(p, q)
                self.user_bias[r.user] = bu + lr * (error - reg * bu)
                self.item_bias[r.movie] = bi + lr * (error - reg * bi)
                for f in range(config.factors):
                    old_p, old_q = p[f], q[f]
                    p[f] = old_p + lr * (error * old_q - reg * old_p)
                    q[f] = old_q + lr * (error * old_p - reg * old_q)
        self.final_rmse = self._rmse(rows)
        if not isfinite(self.final_rmse):
            raise ValueError('Factorization training diverged')
        self.item_parameters = {movie: (self.item_bias[movie], vector) for movie, vector in self.items.items()}

    def predict(self, user: int, movie: int) -> float:
        p, q = self.users.get(user), self.items.get(movie)
        return self.mean + self.user_bias.get(user, 0.0) + self.item_bias.get(movie, 0.0) + (dot(p, q) if p is not None and q is not None else 0.0)

    def _rmse(self, ratings):
        return sqrt(sum((r.stars - self.predict(r.user, r.movie)) ** 2 for r in ratings) / len(ratings))

    def rank(self, user: int, history: tuple[Interaction, ...], k: int) -> list[int]:
        return self._rank(history, k, lambda movie: self.predict(user, movie))

    def rank_fold_in(self, user: int, history: tuple[Interaction, ...], k: int) -> list[int]:
        profile = fold_in(((r.movie, r.stars) for r in history), self.item_parameters,
                          self.mean, self.config.factors)
        if profile is None:
            return self._rank(history, k, lambda movie: self.mean + self.item_bias.get(movie, 0.0))
        bias, vector, _ = profile
        return self._rank(history, k, lambda movie: self.mean + bias + self.item_bias.get(movie, 0.0) +
                          (dot(vector, self.items[movie]) if movie in self.items else 0.0))

    def _rank(self, history, k, score):
        if k < 1:
            raise ValueError('k must be positive')
        seen = {r.movie for r in history}
        return nsmallest(k, self.candidates - seen, key=lambda movie: (-score(movie), -self.counts[movie], movie))
