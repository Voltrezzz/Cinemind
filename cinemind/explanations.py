"""Extractive, catalog-grounded evidence for a TF-IDF recommendation.

Explanations are generated from retrieved records, never from invented facts.
"""
import re


METHOD = "catalog-evidence-v1"


def excerpt(overview: str, term: str | None, width: int = 180) -> str:
    """Return a literal, bounded substring; center it on a matched plot term."""
    if not overview:
        return ""
    for match in re.finditer(r"[^\W\d_]+", overview, flags=re.UNICODE):
        if term is not None and match.group().casefold() == term:
            start = max(0, min(match.start() - width // 2, len(overview) - width))
            return overview[start:start + width]
    return overview[:width]


def explain_pair(seed, candidate, query, vector):
    """Retrieve exact metadata evidence and decompose the pair's cosine score."""
    shared = sorted(query.keys() & vector.keys())
    genres = sorted({g for g in candidate.genres if g.casefold() in
                     {name.casefold() for name in seed.genres}})
    terms = sorted((key for key in shared if key.startswith("plot:")),
                   key=lambda key: (-query[key] * vector[key], key))
    terms = [key.removeprefix("plot:") for key in terms[:5]]
    return {
        "method": METHOD,
        "shared_genres": genres,
        "shared_terms": terms,
        "genre_contribution": round(sum(query[k] * vector[k] for k in shared
                                        if k.startswith("genre:")), 6),
        "plot_contribution": round(sum(query[k] * vector[k] for k in shared
                                       if k.startswith("plot:")), 6),
        "sources": [{"movie_id": movie.id, "title": movie.title, "source": movie.source,
                     "overview_excerpt": excerpt(movie.overview, terms[0] if terms else None)}
                    for movie in (seed, candidate)],
    }
