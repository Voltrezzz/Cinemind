"""Verify actual checkpoint and no-op replay against the CI public SQLite DB."""
import argparse
import json
from pathlib import Path

from cinemind.catalog import Catalog
from cinemind.ingestion import IngestionStore, feed_scope, public_feeds


def verify(path: Path, pages: int):
    db = Catalog('sqlite:///' + str(path))
    db.init(public_only=True)
    store = IngestionStore(db)
    cursor = store.current(feed_scope(public_feeds(pages)))
    if cursor is None or not cursor.completed:
        raise RuntimeError('Expected a completed real-catalog checkpoint')
    movies = store.cohort(cursor)
    revision_before = db.revision_and_source('tmdb')[0]
    with db.connection() as conn:
        db.lock_catalog(conn)
        delta = db.apply_movies(conn, movies)
    revision_after = db.revision_and_source('tmdb')[0]
    assert delta == {'received': len(movies), 'inserted': 0, 'updated': 0,
                     'unchanged': len(movies), 'duplicates': 0}
    assert revision_before == revision_after
    assert store.current(cursor.scope) == cursor
    print('Ingestion replay ' + json.dumps({**delta, 'generation': cursor.generation,
          'revision_before': revision_before, 'revision_after': revision_after}, sort_keys=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state-db', type=Path, required=True)
    parser.add_argument('--pages', type=int, required=True)
    args = parser.parse_args()
    verify(args.state_db, args.pages)
