"""Item-item collaborative filtering over historical positive interactions.

Sparse user/item posting lists provide co-like counts, normalized cosine and
support shrinkage. The model needs neither user identity at inference nor text.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from heapq import nsmallest
from math import sqrt
from typing import Iterable, Protocol


METHOD = 'item-colike-cosine-v1'
POSITIVE = 4.0
MIN_SUPPORT = 5
SHRINKAGE = 10.0


class Interaction(Protocol):
    user: int
    movie: int
    stars: float


@dataclass(frozen=True)
class Association:
    movie_id: int
    score: float
    co_likes: int


class ItemCollaborative:
    def __init__(self, ratings: Iterable[Interaction], candidates: frozenset[int],
                 min_support: int = MIN_SUPPORT, shrinkage: float = SHRINKAGE):
        if min_support < 1 or shrinkage < 0:
            raise ValueError('Invalid support regularization')
        self.candidates = candidates
        self.min_support = min_support
        self.shrinkage = shrinkage
        self.popularity: Counter[int] = Counter()
        by_user: dict[int, set[int]] = defaultdict(set)
        users: dict[int, set[int]] = defaultdict(set)
        for rating in ratings:
            if rating.movie not in candidates:
                continue
            self.popularity[rating.movie] += 1
            if rating.stars >= POSITIVE:
                by_user[rating.user].add(rating.movie)
                users[rating.movie].add(rating.user)
        self._by_user = {user: frozenset(movies) for user, movies in by_user.items()}
        self._users = {movie: frozenset(peers) for movie, peers in users.items()}
        # Per-model bounded cache; no global lifetime or quadratic dense matrix.
        self.associations = lru_cache(maxsize=256)(self._associations)

    def _associations(self, seed: int) -> tuple[Association, ...]:
        peers = self._users.get(seed, frozenset())
        if len(peers) < self.min_support:
            return ()
        counts: Counter[int] = Counter()
        for user in peers:
            counts.update(self._by_user[user])
        items = []
        for movie, common in counts.items():
            if movie == seed or common < self.min_support:
                continue
            cosine = common / sqrt(len(peers) * len(self._users[movie]))
            score = cosine * common / (common + self.shrinkage)
            items.append(Association(movie, score, common))
        return tuple(sorted(items, key=lambda item: (-item.score, -item.co_likes, item.movie_id)))

    def rank(self, user: int, history: tuple[Interaction, ...], k: int) -> list[int]:
        """Score unseen items from signed viewer preferences, with popularity ties.

        A 3-star rating contributes zero; negative feedback penalizes related
        items. Zero-evidence candidates are ranked by historical rating count.
        """
        if k < 1:
            raise ValueError('k must be positive')
        seen = {r.movie for r in history}
        scores: Counter[int] = Counter()
        for r in history:
            weight = (r.stars - 3.0) / 2.0
            if weight:
                for item in self.associations(r.movie):
                    scores[item.movie_id] += weight * item.score
        return nsmallest(k, self.candidates - seen,
                         key=lambda movie: (-scores[movie], -self.popularity[movie], movie))
