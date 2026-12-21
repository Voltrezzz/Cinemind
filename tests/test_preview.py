from pathlib import Path
import json
import shutil
import tempfile
import unittest

from cinemind.demo import DEMO_MOVIES
from cinemind.export_preview import export_preview
from cinemind.recommendation import Recommender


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
            self.assertIn('./catalog.json?v=', app)
            self.assertIn("six fictional movies", html)
            self.assertIn("https://github.com/Voltrezzz/Cinemind", html)
            self.assertTrue((root / "docs/.nojekyll").is_file())
