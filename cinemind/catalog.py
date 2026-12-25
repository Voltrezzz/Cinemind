"""Persistence and catalog queries; SQLite locally, PostgreSQL optionally."""
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
import sqlite3

from .models import Movie
from .cursor import encode_cursor, decode_cursor
from .profiles import SCHEMA as PROFILE_SCHEMA


SCHEMA = (
    """CREATE TABLE IF NOT EXISTS movies (
        id INTEGER PRIMARY KEY,
        title TEXT NOT NULL,
        overview TEXT NOT NULL,
        release_year INTEGER,
        rating REAL NOT NULL CHECK (rating >= 0 AND rating <= 10),
        vote_count INTEGER NOT NULL CHECK (vote_count >= 0),
        poster_path TEXT,
        source TEXT NOT NULL CHECK (source IN ('tmdb', 'demo')),
        backdrop_path TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS movie_genres (
        movie_id INTEGER NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
        genre TEXT NOT NULL,
        PRIMARY KEY (movie_id, genre)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_movies_year ON movies(release_year)",
    "CREATE INDEX IF NOT EXISTS idx_movies_rating ON movies(rating)",
    "CREATE INDEX IF NOT EXISTS idx_genres ON movie_genres(genre)",
    "CREATE INDEX IF NOT EXISTS idx_movies_source_votes ON movies(source, vote_count DESC, id)",
    "CREATE INDEX IF NOT EXISTS idx_movies_source_rating ON movies(source, rating DESC, vote_count DESC, id)",
    "CREATE INDEX IF NOT EXISTS idx_movies_source_year ON movies(source, release_year DESC, id)",
    "CREATE TABLE IF NOT EXISTS catalog_revision (id INTEGER PRIMARY KEY CHECK (id = 1), revision BIGINT NOT NULL)",
)

SORTS = {
    "popular": "m.vote_count DESC, m.id ASC",
    "rating": "m.rating DESC, m.vote_count DESC, m.id ASC",
    "newest": "CASE WHEN m.release_year IS NULL THEN 1 ELSE 0 END, m.release_year DESC, m.id ASC",
    "title": "LOWER(m.title) ASC, m.id ASC",
}


class Catalog:
    def __init__(self, database_url: str):
        self.url = database_url
        self.postgres = self.url.startswith(("postgres://", "postgresql://"))
        if not self.postgres and not self.url.startswith("sqlite:///"):
            raise ValueError("DATABASE_URL must be sqlite:///path or postgresql://...")

    @contextmanager
    def connection(self):
        if self.postgres:
            import psycopg
            conn = psycopg.connect(self.url)
        else:
            path = Path(self.url.removeprefix("sqlite:///"))
            path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(path)
            conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def execute(self, conn, sql, params=()):
        # All SQL is controlled by this module; user values are bound parameters.
        if self.postgres:
            sql = sql.replace("?", "%s")
        return conn.execute(sql, params)

    def init(self, *, public_only=False):
        if public_only and self.postgres:
            raise ValueError("Public checkpoint storage must be a dedicated SQLite database")
        with self.connection() as conn:
            if public_only:
                tables = {row[0] for row in self.execute(conn, "SELECT name FROM sqlite_master WHERE type='table'")}
                if tables & {"profiles", "sessions", "preferences"}:
                    raise ValueError("Refusing to use an account database as a public checkpoint")
            for statement in (*SCHEMA, *(() if public_only else PROFILE_SCHEMA)):
                self.execute(conn, statement)
            self.execute(conn, "INSERT INTO catalog_revision(id, revision) VALUES (1, 0) ON CONFLICT(id) DO NOTHING")
            # Non-destructive migration for databases created in Phases 1-5.
            if self.postgres:
                self.execute(conn, "ALTER TABLE movies ADD COLUMN IF NOT EXISTS backdrop_path TEXT")
            elif "backdrop_path" not in {row[1] for row in self.execute(conn, "PRAGMA table_info(movies)")}:
                self.execute(conn, "ALTER TABLE movies ADD COLUMN backdrop_path TEXT")

    def lock_catalog(self, conn):
        """Serialize catalog writers, including checkpoint commits."""
        if self.postgres:
            self.execute(conn, "SELECT revision FROM catalog_revision WHERE id=1 FOR UPDATE").fetchone()
        else:
            self.execute(conn, "BEGIN IMMEDIATE")

    def apply_movies(self, conn, movies: list[Movie]) -> dict[str, int]:
        """Apply a de-duplicated delta in an existing locked transaction."""
        unique = {m.id: replace(m, genres=tuple(sorted(set(m.genres)))) for m in movies}
        existing = {}
        ids = list(unique)
        for offset in range(0, len(ids), 500):
            batch = ids[offset:offset + 500]
            placeholders = ",".join("?" for _ in batch)
            rows = self.execute(conn, f"SELECT * FROM movies WHERE id IN ({placeholders})", batch).fetchall()
            existing.update({m.id: m for m in self._attach_genres(conn, rows)})
        stats = {"received": len(movies), "inserted": 0, "updated": 0,
                 "unchanged": 0, "duplicates": len(movies) - len(unique)}
        for movie in unique.values():
            previous = existing.get(movie.id)
            if previous == movie:
                stats["unchanged"] += 1
                continue
            if previous is not None and previous.source != movie.source:
                raise ValueError("Movie ID belongs to a different catalog source")
            self.execute(conn, """
                INSERT INTO movies(id, title, overview, release_year, rating,
                                   vote_count, poster_path, source, backdrop_path)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title=excluded.title, overview=excluded.overview,
                    release_year=excluded.release_year, rating=excluded.rating,
                    vote_count=excluded.vote_count, poster_path=excluded.poster_path,
                    source=excluded.source, backdrop_path=excluded.backdrop_path
                """, (movie.id, movie.title, movie.overview, movie.release_year,
                      movie.rating, movie.vote_count, movie.poster_path, movie.source, movie.backdrop_path))
            if previous is None or previous.genres != movie.genres:
                self.execute(conn, "DELETE FROM movie_genres WHERE movie_id=?", (movie.id,))
                for genre in movie.genres:
                    self.execute(conn, "INSERT INTO movie_genres(movie_id, genre) VALUES (?, ?)",
                                 (movie.id, genre))
            stats["inserted" if previous is None else "updated"] += 1
        if stats["inserted"] or stats["updated"]:
            self.execute(conn, "UPDATE catalog_revision SET revision=revision+1 WHERE id=1")
        return stats

    def upsert(self, movies: list[Movie]) -> int:
        with self.connection() as conn:
            self.lock_catalog(conn)
            self.apply_movies(conn, movies)
        return len(movies)

    def _movie(self, row, genres) -> Movie:
        return Movie(*row[:7], tuple(genres), row[7], row[8])

    def _attach_genres(self, conn, rows) -> list[Movie]:
        if not rows:
            return []
        ids = [row[0] for row in rows]
        placeholders = ",".join("?" for _ in ids)
        genre_rows = self.execute(conn,
            f"SELECT movie_id, genre FROM movie_genres WHERE movie_id IN ({placeholders}) ORDER BY genre",
            ids).fetchall()
        groups = {movie_id: [] for movie_id in ids}
        for movie_id, genre in genre_rows:
            groups[movie_id].append(genre)
        return [self._movie(row, groups[row[0]]) for row in rows]

    def get(self, movie_id: int) -> Movie | None:
        with self.connection() as conn:
            rows = self.execute(conn, "SELECT * FROM movies WHERE id=?", (movie_id,)).fetchall()
            movies = self._attach_genres(conn, rows)
            return movies[0] if movies else None

    def get_many(self, movie_ids) -> dict[int, Movie]:
        """Batch library lookups rather than issuing a query for every movie."""
        ids = list(dict.fromkeys(movie_ids))
        result = {}
        with self.connection() as conn:
            for offset in range(0, len(ids), 500):
                batch = ids[offset:offset + 500]
                placeholders = ",".join("?" for _ in batch)
                rows = self.execute(conn, f"SELECT * FROM movies WHERE id IN ({placeholders})", batch).fetchall()
                result.update({movie.id: movie for movie in self._attach_genres(conn, rows)})
        return result

    def revision_and_source(self, source="auto", movie_id=None) -> tuple[int, str | None]:
        """Resolve cache identity with one inexpensive, consistent query."""
        with self.connection() as conn:
            if movie_id is not None:
                row = self.execute(conn, "SELECT revision, (SELECT source FROM movies WHERE id=?) FROM catalog_revision WHERE id=1", (movie_id,)).fetchone()
            elif source == "auto":
                row = self.execute(conn, "SELECT revision, CASE WHEN EXISTS (SELECT 1 FROM movies WHERE source='tmdb') THEN 'tmdb' ELSE 'demo' END FROM catalog_revision WHERE id=1").fetchone()
            elif source in {"tmdb", "demo"}:
                row = self.execute(conn, "SELECT revision, ? FROM catalog_revision WHERE id=1", (source,)).fetchone()
            else:
                raise ValueError("Invalid catalog source")
        return row[0], row[1]

    def source_counts(self) -> dict[str, int]:
        with self.connection() as conn:
            counts = dict(self.execute(conn, "SELECT source, COUNT(*) FROM movies GROUP BY source").fetchall())
        return {"tmdb": counts.get("tmdb", 0), "demo": counts.get("demo", 0)}

    def _source_condition(self, source):
        if source == "auto":
            return ("m.source = CASE WHEN EXISTS (SELECT 1 FROM movies WHERE source = 'tmdb') "
                    "THEN 'tmdb' ELSE 'demo' END", [])
        if source not in {"tmdb", "demo"}:
            raise ValueError("Invalid catalog source")
        return "m.source = ?", [source]

    def genres(self, source="auto") -> list[str]:
        condition, params = self._source_condition(source)
        with self.connection() as conn:
            return [row[0] for row in self.execute(
                conn, f"SELECT DISTINCT g.genre FROM movie_genres g JOIN movies m ON g.movie_id=m.id WHERE {condition} ORDER BY g.genre", params).fetchall()]

    def recommendation_movies(self, movie_id: int) -> list[Movie]:
        """Load a single-source catalog in one query, including all genres."""
        return self._movie_snapshot("m.source = (SELECT source FROM movies WHERE id = ?)", (movie_id,))

    def semantic_movies(self, source: str = "auto") -> list[Movie]:
        """Prefer real TMDB movies in automatic mode; never mix with fixtures."""
        if source == "auto":
            return self._movie_snapshot(
                "m.source = CASE WHEN EXISTS (SELECT 1 FROM movies WHERE source = 'tmdb') "
                "THEN 'tmdb' ELSE 'demo' END", ())
        if source not in {"tmdb", "demo"}:
            raise ValueError("Invalid catalog source")
        return self._movie_snapshot("m.source = ?", (source,))

    def _movie_snapshot(self, condition, params) -> list[Movie]:
        with self.connection() as conn:
            rows = self.execute(conn, f"""
                SELECT m.id, m.title, m.overview, m.release_year, m.rating,
                       m.vote_count, m.poster_path, m.source, m.backdrop_path, g.genre
                FROM movies m LEFT JOIN movie_genres g ON m.id = g.movie_id
                WHERE {condition}
                ORDER BY m.id, g.genre
            """, params).fetchall()
        records = {}
        genres = {}
        for row in rows:
            records.setdefault(row[0], row[:9])
            genres.setdefault(row[0], [])
            if row[9] is not None:
                genres[row[0]].append(row[9])
        return [self._movie(row, genres[mid]) for mid, row in records.items()]

    def search(self, q="", genre="", year=None, min_rating=0.0, sort="popular",
               page=1, page_size=24, source="auto") -> dict:
        if sort not in SORTS:
            raise ValueError("Invalid sort order")
        if not 1 <= page <= 10000 or not 1 <= page_size <= 100:
            raise ValueError("Page or page size out of range")
        if not 0 <= min_rating <= 10 or (year is not None and not 1870 <= year <= 2200):
            raise ValueError("Year or rating out of range")
        condition, selected = self._source_condition(source)
        clauses, params = ["m.rating >= ?", condition], [min_rating, *selected]
        if q.strip():
            term = q.strip().lower().replace("!", "!!").replace("%", "!%").replace("_", "!_")
            clauses.append("(LOWER(m.title) LIKE ? ESCAPE '!' OR LOWER(m.overview) LIKE ? ESCAPE '!')")
            params.extend([f"%{term}%"] * 2)
        if genre:
            clauses.append("EXISTS (SELECT 1 FROM movie_genres g WHERE g.movie_id=m.id AND g.genre=?)")
            params.append(genre)
        if year is not None:
            clauses.append("m.release_year=?")
            params.append(year)
        where = " AND ".join(clauses)
        with self.connection() as conn:
            count = self.execute(conn, f"SELECT COUNT(*) FROM movies m WHERE {where}", params).fetchone()[0]
            rows = self.execute(conn,
                f"""SELECT m.* FROM movies m WHERE {where}
                ORDER BY {SORTS[sort]} LIMIT ? OFFSET ?""",
                [*params, page_size, (page - 1) * page_size]).fetchall()
            movies = self._attach_genres(conn, rows)
        return {"items": [m.as_dict() for m in movies], "total": count,
                "page": page, "page_size": page_size,
                "total_pages": (count + page_size - 1) // page_size}

    def feed(self, source, limit=100, cursor=None):
        """Keyset scan over the existing source/votes/id composite index, no OFFSET or COUNT."""
        if source not in {"tmdb", "demo"} or type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("Invalid feed source or limit")
        with self.connection() as conn:
            self.execute(conn, "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY" if self.postgres else "BEGIN")
            revision = self.execute(conn, "SELECT revision FROM catalog_revision WHERE id=1").fetchone()[0]
            clauses, params = ["source=?"], [source]
            if cursor is not None:
                votes, movie_id = decode_cursor(cursor, source, revision)
                # Leading range condition allows a seek even for mixed DESC/ASC order.
                clauses.append("vote_count<=? AND (vote_count<? OR (vote_count=? AND id>?))")
                params.extend([votes, votes, votes, movie_id])
            rows = self.execute(conn, f"SELECT * FROM movies WHERE {' AND '.join(clauses)} ORDER BY vote_count DESC,id ASC LIMIT ?", [*params, limit+1]).fetchall()
            movies = self._attach_genres(conn, rows[:limit])
            next_cursor = encode_cursor(source, revision, movies[-1].vote_count, movies[-1].id) if len(rows)>limit else None
        return {"items": [m.as_dict() for m in movies], "next_cursor": next_cursor, "revision": revision}
