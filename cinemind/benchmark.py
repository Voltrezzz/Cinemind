"""Repeatable content-ranking timing and parity diagnostic, not a quality metric."""
import argparse
from json import dumps
from pathlib import Path
import sqlite3
from statistics import median
from time import perf_counter

from .catalog import Catalog
from .config import Settings
from .models import Movie
from .recommendation import Recommender


def read_sqlite_catalog(path: Path, source: str) -> list[Movie]:
    """Read movie metadata only, supporting databases before the backdrop migration."""
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(movies)")}
        backdrop = "m.backdrop_path" if "backdrop_path" in columns else "NULL"
        rows = conn.execute(f"""SELECT m.id,m.title,m.overview,m.release_year,m.rating,m.vote_count,
            m.poster_path,m.source,{backdrop},g.genre FROM movies m
            LEFT JOIN movie_genres g ON m.id=g.movie_id WHERE m.source=? ORDER BY m.id,g.genre""", (source,))
        movies, genres = {}, {}
        for row in rows:
            movies.setdefault(row[0], row[:9])
            genres.setdefault(row[0], [])
            if row[9] is not None:
                genres[row[0]].append(row[9])
        return [Movie(*row[:7], tuple(genres[mid]), row[7], row[8]) for mid, row in movies.items()]
    finally:
        conn.close()


def benchmark(movies, query_count=20, limit=5):
    if not movies:
        raise ValueError("No movies in selected catalog")
    if not 1 <= query_count <= 100:
        raise ValueError("query_count must be 1-100")
    ids = sorted(movie.id for movie in movies)
    n = min(query_count, len(ids))
    seeds = [ids[i * len(ids) // n] for i in range(n)]
    cached = Recommender(movies)
    cold, warm = [], []
    for seed in seeds:
        start = perf_counter()
        original = Recommender(movies).rank(seed, limit)
        cold.append((perf_counter() - start) * 1000)
        start = perf_counter()
        reused = cached.rank(seed, limit)
        warm.append((perf_counter() - start) * 1000)
        if original != reused:
            raise RuntimeError("Cached recommendation differed from cold ranking")
        result_ids = [item["movie"]["id"] for item in reused]
        if seed in result_ids or len(result_ids) != len(set(result_ids)):
            raise RuntimeError("Invalid recommendation results")
    return {"source": movies[0].source, "movies": len(movies), "queries": n,
            "cold_median_ms": round(median(cold), 3), "warm_median_ms": round(median(warm), 3),
            "identical_top_k": True, "quality_evaluation": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("demo", "tmdb"), default="tmdb")
    parser.add_argument("--queries", type=int, default=20)
    parser.add_argument("--sqlite-readonly", type=Path, help="Read a separate SQLite catalog without changing it")
    args = parser.parse_args()
    if args.sqlite_readonly:
        movies = read_sqlite_catalog(args.sqlite_readonly, args.source)
    else:
        db = Catalog(Settings.from_env().database_url)
        db.init()
        movies = db.semantic_movies(args.source)
    print(dumps(benchmark(movies, args.queries), indent=2))


if __name__ == "__main__":
    main()
