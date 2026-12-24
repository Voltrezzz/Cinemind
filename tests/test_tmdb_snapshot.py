import json
import shutil
import subprocess
import unittest
from dataclasses import replace
from pathlib import Path

from cinemind.demo import DEMO_MOVIES
from cinemind.export_tmdb_catalog import snapshot
from cinemind.recommendation import Recommender
from cinemind.personalization import rank


class SnapshotTests(unittest.TestCase):
    def test_snapshot_rejects_fictional_data(self):
        with self.assertRaises(ValueError):
            snapshot(DEMO_MOVIES)
        with self.assertRaises(ValueError):
            snapshot([])

    @unittest.skipUnless(shutil.which("node"), "Node needed for cross-runtime parity")
    def test_compact_vector_parity(self):
        # Positive IDs and source are synthetic in this test only. This data
        # is never published by the live TMDB import workflow.
        movies = [replace(m, id=-m.id, source="tmdb") for m in DEMO_MOVIES]
        data = snapshot(movies)
        self.assertNotIn("recommendations", data)
        profile = {1: {"rating": 5, "watchlisted": True}}
        script = """import {previewRequest} from './web/preview.mjs';
          import {rankPreview,savePreference,readPreferences} from './web/personalization.mjs';
          import {readFileSync} from 'node:fs';
          const data=JSON.parse(readFileSync(0,'utf8'));
          const storage=new Map();const store={getItem:key=>storage.get(key)||null,setItem:(key,val)=>storage.set(key,val)};
          savePreference(store,1,{rating:5,watchlisted:true},'tmdb');
          console.log(JSON.stringify({similar:previewRequest(data,'/api/movies/1/recommendations?limit=8').items,personal:rankPreview(data,readPreferences(store,'tmdb')),demo:readPreferences(store)}));"""
        result = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(data),
                                cwd=Path(__file__).resolve().parents[1], text=True, capture_output=True, check=True)
        parsed = json.loads(result.stdout)
        self.assertEqual(parsed["similar"], Recommender(movies).rank(1, 8))
        self.assertEqual(parsed["personal"], rank(movies, profile))
        self.assertEqual(parsed["demo"], {})
