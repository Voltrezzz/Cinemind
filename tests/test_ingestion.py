import io
import json
import sqlite3
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse

from cinemind.cache import CatalogModelCache
from cinemind.catalog import Catalog
from cinemind.ingestion import CheckpointConflict, Feed, IngestionStore, feed_scope, scan
from cinemind.models import Movie
from cinemind.tmdb import TMDBClient, TMDBError


def item(mid, title=None, **extra):
    return {"id": mid, "title": title or f"Fixture {mid}", "overview": "Plot",
            "rating": 7, "vote_average": 7, "vote_count": 20, "genre_ids": [28], **extra}


class Provider:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []
        self.fail_page = None
        self.malformed_page = None

    def __call__(self, request, timeout):
        parsed = urlparse(request.full_url)
        if parsed.path.endswith('/genre/movie/list'):
            payload = {"genres": [{"id": 28, "name": "Action"}, {"id": 18, "name": "Drama"}]}
        else:
            params = parse_qs(parsed.query)
            page = int(params['page'][0])
            self.calls.append(page)
            if page == self.fail_page:
                raise URLError("private connection detail")
            payload = {"page": page, "total_pages": len(self.pages), "results": self.pages[page-1]}
            if page == self.malformed_page:
                payload["results"] = [item(999), {"id": -1, "title": "Invalid"}]
        return io.BytesIO(json.dumps(payload).encode())

    def client(self):
        return TMDBClient("private-token", opener=self, sleep=lambda _: None, jitter=lambda: 0, attempts=2)


class IngestionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.url = "sqlite:///" + str(Path(self.temp.name) / "db.sqlite3")
        self.db = Catalog(self.url)
        self.db.init()
        self.feeds = (Feed(3),)

    def tearDown(self):
        self.temp.cleanup()

    def test_resume_process_restart_and_idempotent_replay(self):
        p = Provider([[item(1), item(1)], [item(2), item(1)], [item(3), item(4, adult=True)]])
        partial, first = scan(self.db, p.client(), self.feeds, budget=1)
        self.assertEqual((partial.next_page, partial.pages, partial.duplicates), (2, 1, 1))
        self.assertEqual(first['inserted'], 1)
        with self.assertRaises(ValueError):
            IngestionStore(self.db).cohort(partial)
        restarted = Catalog(self.url)
        restarted.init()
        complete, second = scan(restarted, p.client(), self.feeds)
        self.assertTrue(complete.completed)
        self.assertTrue(second['resumed'])
        self.assertEqual(p.calls, [1,2,3])
        self.assertEqual((complete.inserted, complete.updated, complete.unchanged, complete.duplicates), (3,0,1,1))
        self.assertEqual([m.id for m in IngestionStore(restarted).cohort(complete)], [1,2,3])
        revision = restarted.revision_and_source('tmdb')[0]
        cached = CatalogModelCache(restarted)
        model = cached.get('tmdb')
        replay, _ = scan(restarted, p.client(), self.feeds)
        self.assertEqual(replay.generation, 2)
        self.assertEqual((replay.inserted, replay.updated, replay.unchanged), (0,0,4))
        self.assertEqual(restarted.revision_and_source('tmdb')[0], revision)
        self.assertIs(cached.get('tmdb'), model)

    def test_moving_feed_cohort_and_metadata_delta_preserve_other_movies(self):
        p = Provider([[item(1), item(2)], [item(3)]])
        before, _ = scan(self.db, p.client(), self.feeds)
        revision = self.db.revision_and_source('tmdb')[0]
        p.pages = [[item(2, 'Renamed', genre_ids=[18]), item(4)]]
        after, _ = scan(self.db, p.client(), self.feeds)
        self.assertEqual((after.inserted, after.updated, after.unchanged), (1,1,0))
        self.assertEqual(self.db.revision_and_source('tmdb')[0], revision+1)
        self.assertEqual(self.db.get(2).genres, ('Drama',))
        self.assertEqual(self.db.get(2).title, 'Renamed')
        self.assertIsNotNone(self.db.get(1))
        self.assertEqual([m.id for m in IngestionStore(self.db).cohort(after)], [2,4])
        self.assertEqual([m.id for m in IngestionStore(self.db).cohort(before)], [1,2,3])

    def test_network_and_malformed_page_leave_cursor_resumable(self):
        p = Provider([[item(1)], [item(2)], [item(3)]])
        p.fail_page = 2
        with self.assertRaises(TMDBError) as raised:
            scan(self.db, p.client(), self.feeds)
        self.assertNotIn('private', str(raised.exception))
        store = IngestionStore(self.db)
        cursor = store.current(feed_scope(self.feeds))
        self.assertEqual((cursor.pages, cursor.next_page), (1,2))
        p.fail_page = None
        p.malformed_page = 2
        with self.assertRaises(TMDBError):
            scan(self.db, p.client(), self.feeds)
        self.assertEqual(store.current(feed_scope(self.feeds)), cursor)
        self.assertIsNone(self.db.get(999))
        p.malformed_page = None
        complete, _ = scan(self.db, p.client(), self.feeds)
        self.assertTrue(complete.completed)
        self.assertEqual(p.calls, [1,2,2,2,2,3])

    def test_transaction_rollback_and_stale_cursor_guard(self):
        store = IngestionStore(self.db)
        cursor = store.begin(feed_scope(self.feeds))
        m = Movie(1,'One','Plot',2020,7,20,None,('Action',))
        with self.assertRaises(sqlite3.IntegrityError):
            store.commit_page(cursor, [m, replace(m,id=2,rating=11)], 3, self.feeds)
        self.assertIsNone(self.db.get(1))
        self.assertEqual(store.current(cursor.scope), cursor)
        self.assertEqual(self.db.revision_and_source('tmdb')[0], 0)
        next_cursor = store.commit_page(cursor, [m], 3, self.feeds)
        with self.assertRaises(CheckpointConflict):
            store.commit_page(cursor, [replace(m,title='Stale')], 3, self.feeds)
        self.assertEqual(self.db.get(1).title, 'One')
        self.assertEqual(store.current(cursor.scope), next_cursor)

    def test_feed_identity_and_resume_completed_no_network(self):
        p = Provider([[item(1)]])
        complete, _ = scan(self.db, p.client(), self.feeds)
        reused, report = scan(self.db, p.client(), self.feeds, new_cycle=False)
        self.assertEqual(complete,reused)
        self.assertEqual(report['http_attempts_this_run'],0)
        different, _ = scan(self.db, p.client(), (Feed(3,query='changed'),))
        self.assertNotEqual(complete.scope,different.scope)
        self.assertEqual(different.generation,1)

    def test_public_database_does_not_create_account_tables(self):
        path = Path(self.temp.name)/'public.sqlite3'
        db = Catalog('sqlite:///'+str(path));db.init(public_only=True)
        scan(db, Provider([[item(1)]]).client(), self.feeds)
        with db.connection() as conn:
            names={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({'movies','ingestion_state','ingestion_members'} <= names)
        self.assertFalse({'profiles','sessions','preferences'} & names)
        with self.assertRaises(ValueError):
            self.db.init(public_only=True)


class RetryTests(unittest.TestCase):
    def test_rate_limit_and_transient_errors_retry_with_delay(self):
        delays, calls = [], []
        def opener(request, timeout):
            calls.append(1)
            if len(calls)==1: raise HTTPError(request.full_url,429,'Limit',{'Retry-After':'4'},None)
            if len(calls)==2: raise HTTPError(request.full_url,503,'Temporary',{},None)
            return io.BytesIO(b'{"genres":[{"id":28,"name":"Action"}]}')
        client=TMDBClient('private',opener=opener,sleep=delays.append,jitter=lambda:0)
        self.assertEqual(client.genre_map(),{28:'Action'})
        self.assertEqual(delays,[4,2])
        self.assertEqual((client.requests,client.retries),(3,2))

    def test_terminal_and_long_retry_after_abort_immediately(self):
        for code,headers in [(401,{}),(429,{'Retry-After':'300'})]:
            delays=[]
            def opener(request,timeout):
                raise HTTPError(request.full_url,code,'private',headers,None)
            client=TMDBClient('private',opener=opener,sleep=delays.append)
            with self.assertRaises(TMDBError) as raised: client.genre_map()
            self.assertNotIn('private',str(raised.exception))
            self.assertEqual((client.requests,client.retries,len(delays)),(1,0,0))


if __name__ == '__main__':
    unittest.main()
