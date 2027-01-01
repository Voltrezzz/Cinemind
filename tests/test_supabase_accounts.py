"""Exercise the exact Supabase migration against CI PostgreSQL with JWT roles.

Supabase supplies auth.users and auth.uid() in production. CI supplies minimal
stand-ins; the tests exercise real PostgreSQL roles, constraints and SQL RPCs.
"""
import os
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from scripts.supabase_config import validate_config, publish


class PublicConfigTests(unittest.TestCase):
    def test_only_publishable_configuration(self):
        valid = {"url": "https://test-project.supabase.co", "publishableKey": "sb_publishable_fixture_only"}
        self.assertEqual(validate_config(valid), valid)
        for config in (
            {**valid, "publishableKey": "sb_secret_fixture"},
            {**valid, "secret": "private"},
            {**valid, "url": "https://example.com"},
            {**valid, "url": "https://test-project.supabase.co/"},
        ):
            with self.assertRaises(ValueError):
                validate_config(config)
        with tempfile.TemporaryDirectory() as directory:
            self.assertFalse(publish(Path(directory), Path(directory) / "not-configured.json"))
            self.assertFalse((Path(directory) / "supabase-config.json").exists())


@unittest.skipUnless(os.getenv("CINEMIND_TEST_POSTGRES_URL"), "requires dedicated PostgreSQL CI database")
class PostgreSQLAccountsTests(unittest.TestCase):
    ALICE = "00000000-0000-4000-8000-000000000001"
    BOB = "00000000-0000-4000-8000-000000000002"
    EVE = "00000000-0000-4000-8000-000000000003"

    def test_real_rpc_authorization_and_social_workflow(self):
        import psycopg
        from psycopg.types.json import Jsonb
        conn = psycopg.connect(os.environ["CINEMIND_TEST_POSTGRES_URL"], autocommit=True)
        self.addCleanup(conn.close)
        # The CI database is disposable. Do not run this against a live project.
        conn.execute("create role anon nologin; create role authenticated nologin")
        conn.execute("create schema auth; create table auth.users(id uuid primary key, raw_user_meta_data jsonb)")
        conn.execute("""create function auth.uid() returns uuid language sql stable as $$
          select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$""")
        sql = Path("supabase/migrations/202612260001_accounts.sql").read_text(encoding="utf-8")
        conn.execute(sql)
        conn.execute(Path("supabase/migrations/202612270001_film_diary.sql").read_text(encoding="utf-8"))
        conn.execute("grant usage on schema auth to authenticated")
        conn.execute(Path("supabase/migrations/202701010001_avatars.sql").read_text(encoding="utf-8"))
        for uid, name in [(self.ALICE,"Alice"),(self.BOB,"bob"),(self.EVE,"eve")]:
            conn.execute("insert into auth.users values (%s,%s)", (uid,Jsonb({"username":name})))
        with self.assertRaises(psycopg.errors.UniqueViolation):
            conn.execute("insert into auth.users values (%s,%s)", ("00000000-0000-4000-8000-000000000004",Jsonb({"username":"ALICE"})))

        def as_user(uid=None):
            conn.execute("reset role")
            conn.execute("select set_config('request.jwt.claim.sub',%s,false)", (uid or "",))
            conn.execute("set role authenticated" if uid else "set role anon")

        def call(name, *args):
            placeholders = ",".join(["%s"] * len(args))
            params=tuple(Decimal(str(arg)) if isinstance(arg,float) else arg for arg in args)
            return conn.execute(f"select public.cinemind_{name}({placeholders})", params).fetchone()[0]

        try:
            as_user()
            self.assertEqual(call("community", 42)["count"], 0)
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                call("save_preference",42,4.5,False,True)
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                call("claim_guest_ratings",Jsonb({"42":4.5}))
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                call("friend_ratings",42)
            as_user(self.ALICE)
            self.assertEqual(call("me")["username"],"alice")
            self.assertIsNone(call("avatar"))
            call("save_avatar","icon:tony")
            call("save_avatar","icon:tyler")
            self.assertEqual(call("avatar"),"icon:tyler")
            with self.assertRaises(psycopg.errors.CheckViolation):
                call("save_avatar","data:image/webp;base64,"+"A"*65536)
            with self.assertRaises(psycopg.errors.CheckViolation):
                call("save_avatar","https://example.invalid/tracking.gif")
            as_user(self.BOB)
            self.assertIsNone(call("avatar"))
            self.assertEqual(conn.execute("select count(*) from public.cinemind_avatars").fetchone()[0],0)
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                conn.execute("insert into public.cinemind_avatars values (%s,'icon:neo')",(self.EVE,))
            as_user()
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                call("avatar")
            as_user(self.ALICE)
            call("save_avatar","")
            self.assertEqual(call("avatar"),"")
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                conn.execute("select * from cinemind_private.preferences")
            with self.assertRaises(psycopg.errors.InvalidParameterValue):
                call("save_preference",42,4.2,False,True)
            call("save_preference",42,4.5,True,True)
            call("save_preference",43,None,True,False)
            self.assertEqual(call("claim_guest_ratings",Jsonb({"42":2.5,"44":3.5})),{"imported":1,"preserved":1})
            rows={r['movie_id']:r for r in call('preferences')}
            self.assertEqual(rows[42]['rating'],4.5);self.assertTrue(rows[42]['seen']);self.assertTrue(rows[42]['watchlisted']);self.assertIsNotNone(rows[44]['rated_at'])
            with self.assertRaises(psycopg.errors.InvalidParameterValue):call('claim_guest_ratings',Jsonb({'45':3.2}))
            call('save_preference',44,None,False,False)
            self.assertEqual(len(call("preferences")),2)
            self.assertEqual(call("preferences")[0]["watchlisted"],True)
            call("friend","bob","request")
            self.assertEqual(call("social")["friends"],[{"username":"bob","status":"outgoing"}])
            with self.assertRaises(psycopg.errors.InvalidParameterValue):
                call("friend","bob","accept")
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                call("suggest_film","bob",42)
            as_user(self.BOB)
            self.assertEqual(call("preferences"),[])
            self.assertEqual(call("social")["friends"],[{"username":"alice","status":"incoming"}])
            self.assertEqual(call("social")["activity"],[])
            self.assertEqual(call("friend_ratings",42),[])
            call("friend","alice","accept")
            activity=call("social")["activity"]
            self.assertEqual(len(activity),1)
            self.assertEqual(activity[0]["movie_id"],42)
            self.assertNotIn("watchlisted",activity[0])
            self.assertNotIn("user_id",activity[0])
            self.assertEqual(call('friend_ratings',42),[{'username':'alice','rating':4.5}])
            call("save_preference",42,3.5,False,False)
            as_user(self.ALICE)
            call("suggest_film","bob",42)
            self.assertEqual(call("social")["activity"][0]["rating"],3.5)
            as_user(self.BOB)
            self.assertEqual(call("social")["suggestions"][0]["movie_id"],42)
            as_user(self.EVE)
            self.assertEqual(call("social"),{"friends":[],"activity":[],"suggestions":[]})
            self.assertEqual(call('friend_ratings',42),[])
            as_user()
            aggregate=call("community",42)
            self.assertEqual(aggregate["count"],2)
            self.assertEqual(aggregate["mean"],4)
            self.assertEqual([row["count"] for row in aggregate["distribution"] if row["rating"] in (3.5,4.5)],[1,1])
            as_user(self.BOB)
            call("friend","alice","remove")
            self.assertEqual(call("social"),{"friends":[],"activity":[],"suggestions":[]})
            self.assertEqual(call('friend_ratings',42),[])
            as_user(self.ALICE)
            self.assertEqual(call("social")["friends"],[])
            call("save_preference",42,None,False,False)
            self.assertEqual(len(call("preferences")),1)
            as_user()
            self.assertEqual(call("community",42)["count"],1)
        finally:
            conn.execute("reset role")
