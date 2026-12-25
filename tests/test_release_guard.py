import json
import tempfile
import unittest
from pathlib import Path
from cinemind.catalog import Catalog
from cinemind.provenance import build_manifest
from scripts.release_guard import verify_artifacts,verify_checkpoint,has_private_key
from test_provenance import fixture


class GuardTests(unittest.TestCase):
    def test_release_allowlist_secret_and_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'assets').mkdir();(root/'assets'/'index.js').write_text('safe');(root/'index.html').write_text('site')
            data,_=fixture();data.update(ingestion={},enrichment={});raw=json.dumps(data).encode();license=b'test license'
            (root/'catalog.json').write_bytes(raw);(root/'movielens-license.txt').write_bytes(license)
            (root/'release-manifest.json').write_text(json.dumps(build_manifest(raw,license,'a'*40,'123')))
            self.assertTrue(verify_artifacts(root,'unique-test-token')['manifest_verified'])
            (root/'assets'/'index.js').write_text('unique-test-token')
            with self.assertRaises(ValueError):verify_artifacts(root,'unique-test-token')
            (root/'assets'/'index.js').write_text('safe');(root/'.env').write_text('secret')
            with self.assertRaises(ValueError):verify_artifacts(root,'unique-test-token')
            self.assertTrue(has_private_key({'rows':[{'user_id':1}]}))

    def test_private_checkpoint_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'public.db';db=Catalog('sqlite:///'+str(path));db.init(public_only=True)
            self.assertTrue(verify_checkpoint(path)['catalog_only'])
            with db.connection() as conn:conn.execute('CREATE TABLE unexpected(id INTEGER)')
            with self.assertRaises(ValueError):verify_checkpoint(path)
