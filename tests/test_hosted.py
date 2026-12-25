import json
import tempfile
import unittest
from pathlib import Path
from importlib.util import find_spec

from cinemind.catalog import Catalog
from cinemind.hosted import decode_release,import_release,load_release
from cinemind.profiles import Profiles
from cinemind.provenance import MODELS,DATASET_FILES,build_manifest


def release_fixture(*,image='https://image.tmdb.org/t/p/w500/poster.jpg',title='Test fixture'):
    # Synthetic records are used only in isolated tests, never by hosted boot.
    movie={'id':1,'source':'tmdb','title':title,'overview':'Test plot','release_year':2020,'rating':8,'vote_count':50,
           'genres':['Drama'],'poster_url':image,'backdrop_url':None,'details':{'cast':[{'id':2,'name':'Test actor'}],
               'directors':[],'keywords':[],'runtime':100,'original_language':'en','fetched_at':100}}
    data={'source':'tmdb','method':'test-content','updated_at':'2026-12-25T00:00:00+00:00','movies':[movie],'vectors':{'1':{'genre:drama':1.0}}}
    hashes={name:'a'*64 for name in DATASET_FILES}
    for key in MODELS:data[key]={'method':key,'source':'fixture','file_sha256':hashes,'noncommercial_only':True,'license':'movielens-license.txt'}
    raw=json.dumps(data).encode();license_raw=b'fixture license';manifest=json.dumps(build_manifest(raw,license_raw,'a'*40,'1')).encode()
    return raw,manifest,license_raw


class HostedTests(unittest.TestCase):
    def test_verified_release_and_safe_image(self):
        raw,manifest,license_raw=release_fixture()
        copies={'catalog.json':raw,'release-manifest.json':manifest,'movielens-license.txt':license_raw}
        loaded=load_release(lambda name,size:copies[name]);self.assertEqual(loaded.movies[0].poster_path,'/poster.jpg')
        self.assertEqual(loaded.details[0][2]['cast'][0]['name'],'Test actor')
        with self.assertRaises(ValueError):decode_release(raw+b' ',manifest,license_raw)
        with self.assertRaises(ValueError):decode_release(*release_fixture(image='https://other.invalid/image.jpg'))

    def test_bootstrap_repeat_and_refresh_preserve_account(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Catalog('sqlite:///'+str(Path(tmp)/'hosted.db'));db.init();release=decode_release(*release_fixture())
            self.assertEqual(import_release(db,release)['inserted'],1)
            p=Profiles(db);profile=p.register('fixture','fixture-password-123')['id'];p.save(profile,1,3.5,False,True)
            revision=db.revision_and_source('tmdb')[0]
            self.assertEqual(import_release(db,release)['unchanged'],1);self.assertEqual(db.revision_and_source('tmdb')[0],revision)
            self.assertEqual(import_release(db,decode_release(*release_fixture(title='Updated test fixture')))['updated'],1)
            self.assertEqual(p.preferences(profile)[1],{'rating':3.5,'watchlisted':False,'seen':True})

    @unittest.skipUnless(find_spec('fastapi') and find_spec('httpx'),'Install test extra')
    def test_public_release_endpoint_does_not_include_private_data(self):
        from fastapi.testclient import TestClient
        from cinemind.api import create_app
        with tempfile.TemporaryDirectory() as tmp:
            db=Catalog('sqlite:///'+str(Path(tmp)/'hosted.db'));db.init();release=decode_release(*release_fixture());import_release(db,release)
            p=Profiles(db);profile=p.register('private_fixture','fixture-password-123')['id'];p.save(profile,1,3.5,False,True)
            with TestClient(create_app(db,public_release=release)) as client:
                self.assertTrue(client.get('/api/catalog').json()['snapshot_available'])
                self.assertEqual(client.get('/api/release/catalog').content,release.catalog)
                self.assertEqual(client.get('/movielens-license.txt').content,release.license)
                self.assertNotIn(b'private_fixture',client.get('/api/release/catalog').content)
                self.assertEqual(client.get('/api/me/social').status_code,401)
