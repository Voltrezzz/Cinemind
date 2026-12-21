from pathlib import Path
import json
import shutil
import tempfile
import unittest
import subprocess

from cinemind.demo import DEMO_MOVIES
from cinemind.export_preview import export_preview
from cinemind.recommendation import Recommender
from cinemind.personalization import rank


class PreviewTests(unittest.TestCase):
    def test_export_is_the_demo_and_matches_python_ranker(self):
        project = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(project / "web", root / "web")
            export_preview(root)
            data = json.loads((root / "docs/static/catalog.json").read_text("utf-8"))
            self.assertTrue(all(movie["source"] == "demo" for movie in data["movies"]))
            engine = Recommender(DEMO_MOVIES)
            for movie in DEMO_MOVIES:
                self.assertEqual(data["recommendations"][str(movie.id)], engine.rank(movie.id, 50))
            html = (root / "docs/index.html").read_text("utf-8")
            self.assertIn('data-catalog="demo"', html)
            self.assertIn('src="./static/app.js?v=', html)
            app = (root / "docs/static/app.js").read_text("utf-8")
            self.assertIn('./semantic.mjs?v=', app)
            self.assertIn('./personalization.mjs?v=', app)
            self.assertIn('./catalog.json?v=', app)
            self.assertIn("six fictional movies", html)
            self.assertIn("https://github.com/Voltrezzz/Cinemind", html)
            self.assertTrue((root / "docs/.nojekyll").is_file())

    @unittest.skipUnless(shutil.which("node"), "Node is needed for cross-runtime parity")
    def test_personalization_browser_python_parity(self):
        project = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(project / "web", root / "web")
            export_preview(root)
            data = json.loads((root / "docs/static/catalog.json").read_text("utf-8"))
            profiles = [{}, {-1: {"rating": 5, "watchlisted": False}},
                        {-2: {"rating": None, "watchlisted": True}, -1: {"rating": 1, "watchlisted": False}},
                        {-3: {"rating": 3, "watchlisted": False}}]
            script = """import {rankPreview} from './web/personalization.mjs';
                import {readFileSync} from 'node:fs';
                const payload = JSON.parse(readFileSync(0, 'utf8'));
                console.log(JSON.stringify(payload.profiles.map(p => rankPreview(payload.data, p))));"""
            result = subprocess.run(["node", "--input-type=module", "-e", script], cwd=project,
                                    input=json.dumps({"data": data, "profiles": profiles}), text=True,
                                    capture_output=True, check=True)
            self.assertEqual(json.loads(result.stdout), [rank(DEMO_MOVIES, p) for p in profiles])
