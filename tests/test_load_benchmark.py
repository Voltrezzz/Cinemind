import unittest
from cinemind.demo import DEMO_MOVIES
from scripts.load_benchmark import workload, run_stage, summarize


class LoadTests(unittest.TestCase):
    def test_bounded_mix_and_status_validation(self):
        routes=workload(DEMO_MOVIES);self.assertEqual(len(routes),48)
        def request(path):
            return (200,{"id":-1,"title":"Title"}) if path.startswith('/api/movies/-') and not path.endswith('limit=5') else (200,{"items":[]})
        report=run_stage(request,routes,4);self.assertEqual(report['successful'],48)
        self.assertEqual(report['routes']['related']['requests'],8)
        bad=run_stage(lambda _: (429,None),routes,4);self.assertEqual(bad['successful'],0);self.assertEqual(bad['statuses'],{'429':48})
        invalid=run_stage(lambda _: (200,{}),routes,1);self.assertEqual(invalid['statuses'],{'invalid_payload':48})
        with self.assertRaises(ValueError):run_stage(request,routes*2,8)

    def test_nearest_rank_p95_for_small_samples(self):
        stats=summarize([('browse',200,1.0),('browse',200,20.0)])
        self.assertEqual(stats['p50_ms'],10.5)
        self.assertEqual(stats['p95_ms'],20.0)
