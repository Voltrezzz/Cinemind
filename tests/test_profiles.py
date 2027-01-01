import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cinemind.catalog import Catalog
from cinemind.demo import DEMO_MOVIES
from cinemind.profiles import Profiles, SESSION_SECONDS


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Catalog("sqlite:///" + str(Path(self.temp.name) / "db.sqlite3"))
        self.db.init()
        self.db.upsert(DEMO_MOVIES)
        self.profiles = Profiles(self.db)

    def test_registration_and_authentication(self):
        first = self.profiles.register("Batman", "example-password-123")
        self.assertEqual(first["username"], "batman")
        self.assertEqual(self.profiles.authenticate("BATMAN", "example-password-123"), first)
        self.assertIsNone(self.profiles.authenticate("batman", "incorrect-pass"))
        self.assertIsNone(self.profiles.authenticate("nobody", "incorrect-pass"))
        with self.assertRaises(ValueError):
            self.profiles.register("batman", "example-password-123")
        with self.assertRaises(ValueError):
            self.profiles.register("bad name", "example-password-123")
        with self.assertRaises(ValueError):
            self.profiles.register("validname", "1234567")
        self.profiles.register("validname", "8charPwd")
        self.assertTrue(self.profiles.authenticate("validname", "8charPwd"))
        with self.db.connection() as conn:
            salt, digest = conn.execute("SELECT salt, password_hash FROM profiles").fetchone()
        self.assertEqual(len(salt), 32)
        self.assertNotEqual(digest, "example-password-123")

    def test_sessions_expire_and_are_revocable(self):
        profile = self.profiles.register("testuser", "example-password-123")
        with patch("cinemind.profiles.time.time", return_value=100):
            token = self.profiles.create_session(profile["id"])
            self.assertEqual(self.profiles.session(token), profile)
            with self.db.connection() as conn:
                stored = conn.execute("SELECT token_hash FROM sessions").fetchone()[0]
            self.assertNotEqual(stored, token)
            self.assertIsNone(self.profiles.session("not-a-real-token"))
            self.profiles.logout(token)
            self.assertIsNone(self.profiles.session(token))
            token = self.profiles.create_session(profile["id"])
        with patch("cinemind.profiles.time.time", return_value=100 + SESSION_SECONDS):
            self.assertIsNone(self.profiles.session(token))

    def test_preferences_isolation_and_persistence(self):
        a = self.profiles.register("viewer_a", "example-password-123")["id"]
        b = self.profiles.register("viewer_b", "example-password-123")["id"]
        self.profiles.save(a, -1, 5, True)
        self.profiles.save(b, -1, 1, False)
        self.profiles.save(a, -2, None, True)
        self.assertEqual(Profiles(self.db).preferences(a)[-1], {"rating": 5, "watchlisted": True, "seen": False})
        self.assertEqual(self.profiles.preferences(b), {-1: {"rating": 1, "watchlisted": False, "seen": False}})
        self.profiles.save(a, -1, None, False)
        self.assertNotIn(-1, self.profiles.preferences(a))
        self.assertIn(-1, self.profiles.preferences(b))
        with self.assertRaises(ValueError):
            self.profiles.save(a, -1, 6, True)
        with self.assertRaises(ValueError):
            self.profiles.save(a, -1, True, False)
        with self.assertRaises(KeyError):
            self.profiles.save(a, 99999, 3, True)
