import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from cinemind.catalog import Catalog
from cinemind.cursor import StaleCursor, decode_cursor, encode_cursor
from cinemind.demo import DEMO_MOVIES


def verify_feed(test,db):
    # Tied votes exercise the ascending ID tie-break, including negative demo IDs.
    movies=[replace(m,vote_count=100 if i<4 else 2) for i,m in enumerate(DEMO_MOVIES)]
    db.init();db.upsert(movies)
    expected=[m.id for m in sorted(movies,key=lambda m:(-m.vote_count,m.id))]
    first=db.feed('demo',3);result=list(first['items']);cursor=first['next_cursor']
    while cursor:
        part=db.feed('demo',3,cursor);result.extend(part['items']);cursor=part['next_cursor']
    test.assertEqual([m['id'] for m in result],expected)
    test.assertEqual(db.feed('tmdb')['items'],[])
    with test.assertRaises(ValueError):db.feed('tmdb',3,first['next_cursor'])
    with test.assertRaises(ValueError):db.feed('demo',3,'!')
    db.upsert([replace(movies[0],title='Modified')])
    with test.assertRaises(StaleCursor):db.feed('demo',3,first['next_cursor'])


class FeedTests(unittest.TestCase):
    def test_sqlite_seek(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Catalog('sqlite:///'+str(Path(tmp)/'db.sqlite3'));verify_feed(self,db)
            with db.connection() as conn:
                plan=db.execute(conn,'EXPLAIN QUERY PLAN SELECT * FROM movies WHERE source=? AND vote_count<=? AND (vote_count<? OR (vote_count=? AND id>?)) ORDER BY vote_count DESC,id ASC LIMIT ?',('demo',100,100,100,-10,10)).fetchall()
            self.assertTrue(any('idx_movies_source_votes' in str(row) for row in plan))

    def test_cursor_validation(self):
        self.assertEqual(decode_cursor(encode_cursor('tmdb',4,100,10),'tmdb',4),(100,10))
        for bad in ('!','e30','W10','a'*201):
            with self.assertRaises(ValueError):decode_cursor(bad,'tmdb',4)

    @unittest.skipUnless(os.getenv('CINEMIND_TEST_POSTGRES_URL'),'PostgreSQL integration service required')
    def test_postgres_seek(self):
        verify_feed(self,Catalog(os.environ['CINEMIND_TEST_POSTGRES_URL']))
