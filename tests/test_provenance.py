import json
import unittest
from cinemind.provenance import build_manifest,verify_manifest,canonical,MODELS,DATASET_FILES


def fixture():
    hashes={name:'a'*64 for name in DATASET_FILES}
    data={'source':'tmdb','method':'test-content','updated_at':'2026-01-01T00:00:00+00:00','movies':[{'id':1,'source':'tmdb','title':'Fixture'}],'vectors':{'1':{'genre:drama':1.0}}}
    for key in MODELS:data[key]={'method':key,'source':'pinned source','file_sha256':hashes,'noncommercial_only':True,'license':'movielens-license.txt'}
    return data,hashes


class ProvenanceTests(unittest.TestCase):
    def test_exact_bytes_and_component_hashes(self):
        data,hashes=fixture();raw=json.dumps(data).encode();manifest=build_manifest(raw,b'license','a'*40,'123',hashes)
        self.assertEqual(verify_manifest(manifest,raw,b'license'),manifest)
        self.assertEqual(len(manifest['models']),5);self.assertFalse(manifest['signed'])
        self.assertEqual(canonical({'a':1,'b':2}),canonical({'b':2,'a':1}))
        with self.assertRaises(ValueError):verify_manifest(manifest,raw+b' ',b'license')
        with self.assertRaises(ValueError):verify_manifest(manifest,raw,b'changed')
        self.assertEqual(manifest['models']['content']['sha256'],canonical(data['vectors']))

    def test_dataset_source_and_model_mismatch_rejected(self):
        data,hashes=fixture()
        with self.assertRaises(ValueError):build_manifest(json.dumps(data).encode(),b'l','a'*40,'123',{**hashes,'ratings.csv':'b'*64})
        data['matrix']['source']='different'
        with self.assertRaises(ValueError):build_manifest(json.dumps(data).encode(),b'l','a'*40,'123')
