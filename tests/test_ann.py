import unittest
from cinemind.ann import SparseLSH,top_k
from scripts.ann_benchmark import benchmark


class ANNTests(unittest.TestCase):
    def test_determinism_identical_neighbor_and_probing(self):
        vectors={1:{'a':1.},2:{'a':1.},3:{'b':1.},4:{'c':1.}}
        index=SparseLSH(vectors);new=SparseLSH(dict(reversed(list(vectors.items()))))
        self.assertEqual(index.signature(vectors[1]),new.signature(vectors[1]))
        self.assertIn(2,index.candidates(1,probes=0));self.assertNotIn(1,index.candidates(1))
        self.assertTrue(index.candidates(1,probes=0)<=index.candidates(1,probes=1))
        self.assertEqual(top_k(vectors,1,vectors,{m:0 for m in vectors},2),[(2,1.)])
        report=benchmark({'source':'test','movies':[{'id':m,'vote_count':0} for m in vectors],'vectors':vectors},4,1)
        self.assertEqual(report['variants'][0]['mean_recall_at_k'],1)
        self.assertFalse(report['production_enabled']);self.assertFalse(report['quality_evaluation'])
