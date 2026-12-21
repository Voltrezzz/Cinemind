import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cinemind.config import Settings


class SettingsTests(unittest.TestCase):
    def test_local_env_and_shell_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text('# comment\nTMDB_ACCESS_TOKEN="fixture-token"\nDATABASE_URL=sqlite:///fixture.db\nCINEMIND_SECURE_COOKIES=true\nIGNORED=anything\n', encoding="utf-8")
            with patch.dict(os.environ, {}, clear=True):
                settings = Settings.from_env(path)
                self.assertEqual(settings.tmdb_access_token, "fixture-token")
                self.assertEqual(settings.database_url, "sqlite:///fixture.db")
                self.assertTrue(settings.secure_cookies)
            with patch.dict(os.environ, {"TMDB_ACCESS_TOKEN": "shell-token"}, clear=True):
                self.assertEqual(Settings.from_env(path).tmdb_access_token, "shell-token")
