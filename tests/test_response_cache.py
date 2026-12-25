import unittest
from concurrent.futures import ThreadPoolExecutor
from cinemind.cache import CatalogResponseCache


class DB:
    revision=1
    def revision_and_source(self):return self.revision,'tmdb'


class ResponseCacheTests(unittest.TestCase):
    def test_lru_ttl_copy_revision_and_failed_load(self):
        db=DB();now=[0];cache=CatalogResponseCache(db,capacity=2,ttl=10,clock=lambda:now[0]);loads=[]
        def load():loads.append(1);return {'items':[1]}
        value=cache.get(('a',),load);value['items'].append(2)
        self.assertEqual(cache.get(('a',),load),{'items':[1]})
        cache.get(('b',),load);cache.get(('a',),load);cache.get(('c',),load)
        self.assertNotIn(('b',),cache.entries);self.assertEqual(cache.info()['evictions'],1)
        now[0]=11;cache.get(('a',),load);self.assertEqual(len(loads),4)
        db.revision=2;cache.get(('a',),load);self.assertEqual(len(loads),5);self.assertEqual(cache.info()['entries'],1)
        with self.assertRaises(RuntimeError):cache.get(('error',),lambda: (_ for _ in ()).throw(RuntimeError()))
        self.assertNotIn(('error',),cache.entries)

    def test_stampede_and_concurrent_revision_change(self):
        db=DB();cache=CatalogResponseCache(db);loads=[]
        def load():loads.append(1);return [1]
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(list(pool.map(lambda _:cache.get(('same',),load),range(20))),[[1]]*20)
        self.assertEqual(len(loads),1)
        def changed():db.revision+=1;return [2]
        cache.get(('changing',),changed);self.assertNotIn(('changing',),cache.entries)
