import tempfile
import unittest
from pathlib import Path

from cinemind.catalog import Catalog
from cinemind.demo import DEMO_MOVIES
from cinemind.migrations import apply_plan, migration_plan
from cinemind.profiles import Profiles


class SocialTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.db=Catalog('sqlite:///'+str(Path(tmp.name)/'social.db'));self.db.init();self.db.upsert(DEMO_MOVIES)
        self.p=Profiles(self.db)
        self.a,self.b,self.c=[self.p.register(name,'fixture-password-123')['id'] for name in ('alice','bob','carol')]

    def test_half_ratings_watched_and_histogram(self):
        self.p.save(self.a,-1,3.5,False,True);self.p.save(self.b,-1,4.5,False,False)
        self.assertEqual(self.p.community_ratings(-1)['mean'],4)
        self.assertEqual(self.p.community_ratings(-1)['count'],2)
        self.assertEqual(self.p.community_ratings(-1)['distribution'][6],{'rating':3.5,'count':1})
        self.p.save(self.a,-1,None,False) # legacy caller must preserve watched
        self.assertTrue(self.p.preferences(self.a)[-1]['seen'])
        self.assertEqual(self.p.community_ratings(-1)['count'],1)
        self.p.save(self.a,-1,None,False,False);self.assertEqual(self.p.preferences(self.a),{})
        for rating in (True,0,3.2,5.5,float('nan'),float('inf')):
            with self.assertRaises(ValueError):self.p.save(self.a,-1,rating,False,False)
        self.p.save(self.a,-1,.5,False,True);self.assertEqual(self.p.preferences(self.a)[-1]['rating'],.5)

    def test_mutual_consent_and_suggestions(self):
        self.p.save(self.b,-1,4.5,False,True);self.p.save(self.b,-2,None,True,False)
        self.p.friend_action(self.a,'bob','request')
        self.assertEqual(self.p.social(self.a)['activity'],[])
        self.assertEqual(self.p.social(self.b)['friends'][0]['status'],'incoming')
        with self.assertRaises(ValueError):self.p.friend_action(self.a,'bob','accept')
        with self.assertRaises(ValueError):self.p.suggest(self.a,'bob',-1)
        self.p.friend_action(self.b,'alice','accept')
        items=self.p.social(self.a)['activity'];self.assertEqual(len(items),1);self.assertEqual(items[0]['rating'],4.5)
        self.assertEqual(self.p.social(self.c)['activity'],[])
        self.p.suggest(self.b,'alice',-1);self.assertEqual(self.p.social(self.a)['suggestions'][0]['movie_id'],-1)
        self.p.friend_action(self.a,'bob','remove')
        self.assertEqual(self.p.social(self.a),{'friends':[],'activity':[],'suggestions':[]})
        self.assertEqual(self.p.social(self.b)['friends'],[])

    def test_migration_preserves_original_preferences(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Catalog('sqlite:///'+str(Path(tmp)/'old.db'))
            with db.connection() as conn:apply_plan(db,conn,migration_plan()[:-1])
            db.upsert(DEMO_MOVIES);old=Profiles(db).register('olduser','fixture-password-123')['id']
            with db.connection() as conn:db.execute(conn,'INSERT INTO preferences VALUES (?,?,?,?)',(old,-1,4,1))
            self.assertEqual(db.init(),['account:2'])
            self.assertEqual(Profiles(db).preferences(old)[-1],{'rating':4,'watchlisted':True,'seen':False})

