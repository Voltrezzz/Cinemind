"""Sparse, content-based TF-IDF recommender with exact cosine similarity.

This implementation uses the standard library so the model is inspectable
and reproducible without an ML package. It requires no user interaction data.
"""
from collections import Counter
from math import log, sqrt
import re

from .models import Movie


METHOD = "tfidf-cosine-v1"
GENRE_WEIGHT = 2.0
STOP_WORDS = frozenset("""
    a an and are as at be been but by can could for from had has have he her
    him his how i in into is it its me more my of on or our she so than that
    the their them then there these they this those through to too up upon
    was we were what when where which who will with would you your
""".split())


def features(movie: Movie) -> Counter[str]:
    words = re.findall(r"[^\W\d_]+", movie.overview.casefold(), flags=re.UNICODE)
    counts = Counter("plot:" + w for w in words if len(w) > 1 and w not in STOP_WORDS)
    for genre in set(g.casefold().strip() for g in movie.genres if g.strip()):
        # A multi-word genre is one categorical feature, not separate words.
        counts["genre:" + genre] = 1
    return counts


def sparse_cosine(a: dict[str, float], b: dict[str, float]) -> float:
    """Dot product of L2-normalized sparse vectors."""
    if len(a) > len(b):
        a, b = b, a
    return min(1.0, sum(a[key] * b.get(key, 0.0) for key in a))


class Recommender:
    def __init__(self, movies: list[Movie]):
        if len({m.id for m in movies}) != len(movies):
            raise ValueError("Movie IDs must be unique")
        if len({m.source for m in movies}) > 1:
            raise ValueError("Fit demo and TMDB catalogs separately")
        self.movies = {movie.id: movie for movie in movies}
        documents = {movie.id: features(movie) for movie in movies}
        df = Counter(term for document in documents.values() for term in document)
        self.idf = {term: log((1 + len(movies)) / (1 + freq)) + 1
                    for term, freq in df.items()}
        self.vectors = {
            movie_id: self._vectorize(document) for movie_id, document in documents.items()
        }

    def _vectorize(self, document: Counter[str]) -> dict[str, float]:
        vector = {
            term: (1 + log(count)) * self.idf[term]
            * (GENRE_WEIGHT if term.startswith("genre:") else 1)
            for term, count in document.items()
        }
        norm = sqrt(sum(weight * weight for weight in vector.values()))
        return {term: weight / norm for term, weight in vector.items()} if norm else {}

    def rank(self, movie_id: int, limit: int = 10) -> list[dict]:
        if not 1 <= limit <= 50:
            raise ValueError("Limit must be between 1 and 50")
        if movie_id not in self.movies:
            raise KeyError(movie_id)
        seed = self.movies[movie_id]
        query = self.vectors[movie_id]
        ranked = []
        for candidate_id, vector in self.vectors.items():
            if candidate_id == movie_id:
                continue
            score = sparse_cosine(query, vector)
            if score > 0:
                ranked.append((score, self.movies[candidate_id]))
        # Popularity only breaks equal-score ties, not the similarity score.
        ranked.sort(key=lambda pair: (-pair[0], -pair[1].vote_count, pair[1].id))
        results = []
        for score, movie in ranked[:limit]:
            vector = self.vectors[movie.id]
            terms = sorted(
                (key for key in query.keys() & vector.keys() if key.startswith("plot:")),
                key=lambda key: (-query[key] * vector[key], key),
            )
            seed_genres = {g.casefold() for g in seed.genres}
            results.append({
                "movie": movie.as_dict(),
                "similarity": round(score, 6),
                "shared_genres": sorted({g for g in movie.genres if g.casefold() in seed_genres}),
                "shared_terms": [term.removeprefix("plot:") for term in terms[:5]],
            })
        return results


def popularity_baseline(movies: list[Movie], movie_id: int, limit: int) -> list[int]:
    seed = next((m for m in movies if m.id == movie_id), None)
    if seed is None:
        raise KeyError(movie_id)
    return [m.id for m in sorted(movies, key=lambda m: (-m.vote_count, m.id))
            if m.id != movie_id and m.source == seed.source][:limit]
