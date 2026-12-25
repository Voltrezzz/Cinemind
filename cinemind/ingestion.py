"""Resumable, delta-writing TMDB discovery scans.

The provider's mutable discovery pages are not a transaction log. A cursor
records completed *requests*, not a guarantee that remote membership is frozen.
Each page's metadata, membership and progress commit atomically locally.
"""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import time

from .catalog import Catalog
from .tmdb import TMDBClient

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS ingestion_state (
        scope TEXT PRIMARY KEY, generation BIGINT NOT NULL, feed_index INTEGER NOT NULL,
        next_page INTEGER NOT NULL, completed INTEGER NOT NULL CHECK (completed IN (0, 1)),
        pages INTEGER NOT NULL, received INTEGER NOT NULL, inserted INTEGER NOT NULL,
        updated INTEGER NOT NULL, unchanged INTEGER NOT NULL, duplicates INTEGER NOT NULL,
        started_at BIGINT NOT NULL, updated_at BIGINT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS ingestion_members (
        scope TEXT NOT NULL, generation BIGINT NOT NULL,
        movie_id INTEGER NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
        PRIMARY KEY(scope, generation, movie_id)
    )""",
)


@dataclass(frozen=True)
class Feed:
    pages: int
    query: str = ""
    sort_by: str = "popularity.desc"
    original_language: str = ""

    def __post_init__(self):
        if type(self.pages) is not int or not 1 <= self.pages <= 50 or len(self.query) > 200:
            raise ValueError("Use 1–50 pages per feed and at most 200 query characters")
        if self.sort_by not in {"popularity.desc", "vote_average.desc"}:
            raise ValueError("Unsupported discovery ordering")


def public_feeds(pages=20):
    return (Feed(pages), Feed(5, sort_by="vote_average.desc"),
            Feed(5, original_language="ta"), Feed(5, original_language="hi"))


def feed_scope(feeds):
    return sha256(json.dumps({"version": 1, "feeds": [asdict(f) for f in feeds]},
                             sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class Cursor:
    scope: str
    generation: int
    feed_index: int
    next_page: int
    completed: int
    pages: int
    received: int
    inserted: int
    updated: int
    unchanged: int
    duplicates: int
    started_at: int
    updated_at: int


class CheckpointConflict(RuntimeError):
    pass


class IngestionStore:
    def __init__(self, db: Catalog):
        self.db = db
        with db.connection() as conn:
            db.lock_catalog(conn)
            for statement in SCHEMA:
                db.execute(conn, statement)

    def _read(self, conn, scope):
        row = self.db.execute(conn, """SELECT scope,generation,feed_index,next_page,completed,
            pages,received,inserted,updated,unchanged,duplicates,started_at,updated_at
            FROM ingestion_state WHERE scope=?""", (scope,)).fetchone()
        return Cursor(*row) if row else None

    def current(self, scope):
        with self.db.connection() as conn:
            return self._read(conn, scope)

    def begin(self, scope, *, new_cycle=True):
        with self.db.connection() as conn:
            self.db.lock_catalog(conn)
            previous = self._read(conn, scope)
            if previous and (not previous.completed or not new_cycle):
                return previous
            generation = previous.generation + 1 if previous else 1
            now = int(time.time())
            self.db.execute(conn, """INSERT INTO ingestion_state
                VALUES (?, ?, 0, 1, 0, 0, 0, 0, 0, 0, 0, ?, ?)
                ON CONFLICT(scope) DO UPDATE SET generation=excluded.generation,
                   feed_index=0,next_page=1,completed=0,pages=0,received=0,inserted=0,
                   updated=0,unchanged=0,duplicates=0,started_at=excluded.started_at,updated_at=excluded.updated_at""",
                (scope, generation, now, now))
            # Retain the previous cohort during a new scan; never delete movies or preferences.
            self.db.execute(conn, "DELETE FROM ingestion_members WHERE scope=? AND generation < ?",
                            (scope, generation - 1))
            return self._read(conn, scope)

    def commit_page(self, cursor, movies, total_pages, feeds):
        if cursor.completed or cursor.feed_index >= len(feeds):
            raise ValueError("No pending page")
        if any(m.id <= 0 or m.source != "tmdb" for m in movies):
            raise ValueError("Ingestion accepts only real-catalog TMDB records")
        if type(total_pages) is not int or total_pages < 0:
            raise ValueError("Invalid provider page count")
        feed_index, page = cursor.feed_index, cursor.next_page
        if page >= min(feeds[feed_index].pages, total_pages):
            feed_index, page = feed_index + 1, 1
        else:
            page += 1
        with self.db.connection() as conn:
            self.db.lock_catalog(conn)
            # Check after acquiring the shared writer lock: concurrent workers
            # may fetch the same remote page, but only one can advance this cursor.
            if self._read(conn, cursor.scope) != cursor:
                raise CheckpointConflict("Ingestion checkpoint advanced by another worker; rerun to resume.")
            delta = self.db.apply_movies(conn, movies)
            for mid in sorted({m.id for m in movies}):
                self.db.execute(conn, "INSERT INTO ingestion_members(scope,generation,movie_id) VALUES (?,?,?) ON CONFLICT DO NOTHING",
                                (cursor.scope, cursor.generation, mid))
            self.db.execute(conn, """UPDATE ingestion_state SET feed_index=?,next_page=?,completed=?,
                pages=pages+1,received=received+?,inserted=inserted+?,updated=updated+?,
                unchanged=unchanged+?,duplicates=duplicates+?,updated_at=? WHERE scope=?""",
                (feed_index, page, int(feed_index == len(feeds)), delta["received"], delta["inserted"],
                 delta["updated"], delta["unchanged"], delta["duplicates"], int(time.time()), cursor.scope))
            return self._read(conn, cursor.scope)

    def cohort(self, cursor):
        if not cursor.completed:
            raise ValueError("Cannot publish an incomplete discovery scan")
        return self.db._movie_snapshot("""m.source='tmdb' AND EXISTS (
            SELECT 1 FROM ingestion_members x WHERE x.scope=? AND x.generation=? AND x.movie_id=m.id)""",
            (cursor.scope, cursor.generation))


def scan(db: Catalog, client: TMDBClient, feeds, *, budget=100, new_cycle=True):
    """Run one bounded scan, resuming any incomplete generation.

    The response is fetched outside the DB lock; the compare-and-commit step
    protects against stale concurrent cursors. Errors leave the last committed
    page and its cohort membership intact.
    """
    feeds = tuple(feeds)
    if not feeds or not 1 <= budget <= 200:
        raise ValueError("Require feeds and a page budget from 1 to 200")
    store = IngestionStore(db)
    cursor = store.begin(feed_scope(feeds), new_cycle=new_cycle)
    start = cursor
    before_requests, before_retries = client.requests, client.retries
    if not cursor.completed:
        genres = client.genre_map()
        while not cursor.completed and cursor.pages - start.pages < budget:
            feed = feeds[cursor.feed_index]
            movies, total = client.fetch_page(cursor.next_page, genres, feed.query,
                sort_by=feed.sort_by, original_language=feed.original_language)
            cursor = store.commit_page(cursor, movies, total, feeds)
    report = {**asdict(cursor), "resumed": start.pages > 0 and not start.completed,
              "start_feed": start.feed_index, "start_page": start.next_page,
              "pages_this_run": cursor.pages - start.pages,
              "http_attempts_this_run": client.requests - before_requests,
              "retries_this_run": client.retries - before_retries}
    return cursor, report
