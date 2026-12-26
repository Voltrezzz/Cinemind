import io
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from urllib.parse import parse_qs,urlparse

from cinemind.catalog import Catalog
from cinemind.demo import DEMO_MOVIES
from cinemind.enrichment import enrich, normalize_details, TTL
from cinemind.tmdb import TMDBClient, TMDBError


def details(mid):
    return {"id":mid,"runtime":110,"original_language":"ta","credits":{"cast":[{"id":2,"name":"Actor","private":"ignored"},{"id":2,"name":"Duplicate"}],"crew":[{"id":3,"name":"Director","job":"Director"},{"id":4,"name":"Producer","job":"Producer"}]},"keywords":{"keywords":[{"id":5,"name":"Space"}]},"unapproved":"not exported"}


class Client:
    def __init__(self):self.calls=[];self.fail=False
    def movie_details(self,mid):
        self.calls.append(mid)
        if self.fail:raise TMDBError("Unavailable")
        return details(mid)


class EnrichmentTests(unittest.TestCase):
    def test_allowlist_and_identity(self):
        result=normalize_details(1,details(1))
        self.assertEqual(result["cast"],[{"id":2,"name":"Actor"}])
        self.assertEqual(result["directors"],[{"id":3,"name":"Director"}])
        self.assertNotIn("unapproved",result)
        with self.assertRaises(ValueError):normalize_details(2,details(1))
        with self.assertRaises(ValueError):normalize_details(1,{**details(1),"adult":True})

    def test_request_append(self):
        def opener(req,timeout):
            parts=urlparse(req.full_url)
            self.assertTrue(parts.path.endswith('/movie/1'));self.assertEqual(parse_qs(parts.query)['append_to_response'],['credits,keywords,reviews'])
            return io.BytesIO(json.dumps(details(1)).encode())
        self.assertEqual(TMDBClient('secret',opener=opener).movie_details(1)['id'],1)

    def test_public_review_preview_allowlist(self):
        data=details(1);data['reviews']={'results':[{'id':'review-1','author':'Viewer','content':'A thoughtful film. '*30,'author_details':{'rating':8,'username':'not exported'},'created_at':'2026-01-01T12:30:00Z','url':'https://example.invalid'}]*4}
        rows=normalize_details(1,data)['reviews'];self.assertEqual(len(rows),3)
        self.assertEqual(set(rows[0]),{'id','author','excerpt','rating','date'})
        self.assertLessEqual(len(rows[0]['excerpt']),240);self.assertEqual(rows[0]['rating'],8)
        self.assertNotIn('username',json.dumps(rows))

    def test_budget_refresh_stale_failure_and_current_cohort(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Catalog('sqlite:///'+str(Path(tmp)/'catalog.db'));db.init(public_only=True)
            movies=[replace(m,id=-m.id,source='tmdb') for m in DEMO_MOVIES[:3]];db.upsert(movies)
            client=Client();pause=lambda _:None
            first,stats=enrich(db,client,movies,1,now=100,sleep=pause)
            self.assertEqual((len(first),stats['refreshed']), (1,1))
            second,stats=enrich(db,client,movies,3,now=101,sleep=pause)
            self.assertEqual((len(second),stats['refreshed'],stats['fresh_reused']), (3,2,1))
            self.assertEqual(len(set(client.calls)),3);client.fail=True
            stale,stats=enrich(db,client,movies[:2],3,now=102+TTL,sleep=pause)
            self.assertEqual((len(stale),stats['failed'],stats['stale']), (2,2,2))
            self.assertEqual(stale[movies[0].id],second[movies[0].id])
