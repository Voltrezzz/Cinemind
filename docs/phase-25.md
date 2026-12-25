# Phase 25: Bounded HTTP load testing (E1)

`python -m scripts.load_benchmark --catalog path/to/catalog.json --output build/evaluation/http-load.json` loads only public movie metadata into a new temporary SQLite database, starts one Uvicorn instance bound to an ephemeral `127.0.0.1` port, and tests its HTTP API. Without `--catalog`, it uses clearly labeled demo fixtures. No external URL, redirects, proxy or existing user database is accepted. Normal rate limits and response caches remain active.

After a six-request warmup, each closed-loop stage sends 48 identical mixed route requests at concurrency 1, 4 and 8 (150 total including warmup, below normal rate limits). The stages share one process and progressively warmed caches. Browse, detail, related, keyset feed and genres are covered. Each stage reports HTTP status, successful responses, wall time, throughput, median and nearest-rank p95 latency, and endpoint-level diagnostics. JSON response shape is checked; non-200, malformed or transport failures fail the validation pipeline. CI runs on the real public snapshot and uploads the report. It is a short local single-process smoke workload, not a capacity limit, saturation test, production SLA, public Pages benchmark or internet latency measurement. No brittle absolute latency threshold is asserted.

## Initial measured release

| Concurrency | Requests | Successful | Throughput (req/s) | Median (ms) |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 48 | 48 | 162.86 | 5.227 |
| 4 | 48 | 48 | 330.83 | 10.591 |
| 8 | 48 | 48 | 316.50 | 21.787 |

The six warmup requests also succeeded; 638 real movies, 150/150 successful. [Initial report](evaluation/phases-25-29-initial-release.json) and [CI run](https://github.com/Voltrezzz/Cinemind/actions/runs/51792252868). The initial p95 estimator used a floor position and was later corrected to nearest-rank; the original p95 numbers are not used here. [Corrected rerun](https://github.com/Voltrezzz/Cinemind/actions/runs/51792701646). This short closed-loop experiment cannot establish production capacity, and higher concurrency was not faster than concurrency four on the observed runner.
