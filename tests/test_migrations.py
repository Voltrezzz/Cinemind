import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from cinemind.catalog import Catalog
from cinemind.demo import DEMO_MOVIES
from cinemind.migrations import Migration,apply_plan,migration_plan


class MigrationTests(unittest.TestCase):
    def test_concurrent_boot_and_preservation(self):
        with tempfile.TemporaryDirectory() as tmp:
            url='sqlite:///'+str(Path(tmp)/'db.sqlite3');db=Catalog(url)
            with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(lambda _:Catalog(url).init(),range(4)))
            self.assertEqual(sum(len(r) for r in results),4)
            db.upsert(DEMO_MOVIES);self.assertEqual(db.init(),[]);self.assertEqual(db.get(-1),DEMO_MOVIES[0])
            with db.connection() as conn:self.assertEqual(db.execute(conn,'SELECT COUNT(*) FROM schema_migrations').fetchone()[0],4)

    def test_public_legacy_and_privacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Catalog('sqlite:///'+str(Path(tmp)/'legacy.db'))
            with db.connection() as conn:
                conn.execute('CREATE TABLE movies(id INTEGER PRIMARY KEY,title TEXT,overview TEXT,release_year INTEGER,rating REAL,vote_count INTEGER,poster_path TEXT,source TEXT)')
                conn.execute("INSERT INTO movies VALUES(1,'Legacy','Plot',2000,8,30,NULL,'tmdb')")
            self.assertEqual(db.init(public_only=True),['catalog:1','catalog:2','catalog:3'])
            self.assertEqual(db.get(1).title,'Legacy');self.assertIsNone(db.get(1).backdrop_path)
            with db.connection() as conn:
                names={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                self.assertFalse(names & {'profiles','sessions','preferences'})
            db.init()
            with self.assertRaises(ValueError):db.init(public_only=True)

    def test_rollback_and_ledger_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Catalog('sqlite:///'+str(Path(tmp)/'db.sqlite3'));db.init(public_only=True)
            plan=(*migration_plan(True),Migration('catalog',4,('CREATE TABLE must_rollback(id INTEGER)','INVALID SQL')))
            with self.assertRaises(sqlite3.OperationalError):
                with db.connection() as conn:
                    conn.execute('BEGIN IMMEDIATE');apply_plan(db,conn,plan)
            with db.connection() as conn:
                self.assertIsNone(conn.execute("SELECT name FROM sqlite_master WHERE name='must_rollback'").fetchone())
                conn.execute("UPDATE schema_migrations SET checksum='changed' WHERE version=1")
            with self.assertRaises(ValueError):db.init(public_only=True)

    @unittest.skipUnless(os.getenv('CINEMIND_TEST_POSTGRES_URL'),'PostgreSQL integration service required')
    def test_postgres_migration_ledger(self):
        db=Catalog(os.environ['CINEMIND_TEST_POSTGRES_URL']);db.init();self.assertEqual(db.init(),[])
        with db.connection() as conn:
            rows=db.execute(conn,'SELECT namespace,version,checksum FROM schema_migrations').fetchall()
        self.assertEqual({(n,v):c for n,v,c in rows},{(m.namespace,m.version):m.checksum for m in migration_plan()})
