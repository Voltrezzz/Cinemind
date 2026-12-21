"""Hybrid user-content affinity and popularity ranking, no model download needed."""
from math import log1p

from .recommendation import Recommender, sparse_cosine
from .explanations import explain_pair

METHOD = "hybrid-preferences-v1"


def signal(preference):
    rating = preference.get("rating")
    return (rating - 3) / 2 if rating is not None else (0.35 if preference.get("watchlisted") else 0)


def rank(movies, preferences, limit=10):
    return rank_model(Recommender(movies), preferences, limit)


def rank_model(model, preferences, limit=10):
    if not 1 <= limit <= 50:
        raise ValueError("Limit must be between 1 and 50")
    movies = model.movies.values()
    signals = [(mid, signal(pref)) for mid, pref in preferences.items() if mid in model.movies]
    signals = [(mid, weight) for mid, weight in signals if weight]
    total = sum(abs(weight) for _, weight in signals)
    # Cap signal confidence for weak watchlist-only profiles.
    denominator = max(1, total)
    max_votes = max((m.vote_count for m in movies), default=0)
    ranked = []
    for movie in movies:
        if movie.id in preferences:
            continue
        contributions = [(mid, weight * sparse_cosine(model.vectors[mid], model.vectors[movie.id]))
                         for mid, weight in signals]
        affinity = sum(value for _, value in contributions) / denominator
        popularity = log1p(movie.vote_count) / log1p(max_votes) if max_votes else 0
        prior = 0.5 * popularity + 0.5 * movie.rating / 10
        score = 0.8 * affinity + 0.2 * prior if signals else prior
        evidence = sorted(((mid, value) for mid, value in contributions if value > 0),
                          key=lambda item: (-item[1], item[0]))[:2]
        negative = sorted(((mid, value) for mid, value in contributions if value < 0),
                          key=lambda item: (item[1], item[0]))[:2]
        ranked.append((score, movie, affinity, prior, evidence, negative))
    ranked.sort(key=lambda row: (-round(row[0], 6), -row[1].vote_count, row[1].id))
    return {"method": METHOD, "personalized": bool(signals), "items": [
        {"movie": movie.as_dict(), "score": round(score, 6), "affinity": round(affinity, 6),
         "prior": round(prior, 6), "because": [model.movies[mid].title for mid, _ in positive],
         "evidence": [{"direction": "positive" if value > 0 else "negative",
                       "rating": preferences[mid].get("rating"),
                       "watchlisted": preferences[mid].get("watchlisted", False),
                       "pair": explain_pair(model.movies[mid], movie, model.vectors[mid], model.vectors[movie.id])}
                      for mid, value in positive + negative]}
        for score, movie, affinity, prior, positive, negative in ranked[:limit]
    ]}
