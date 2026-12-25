# Phase 23: Approximate nearest-neighbor experiment (C7)

`python -m scripts.ann_benchmark catalog.json --output report.json` uses the exported normalized sparse content vectors. A deterministic BLAKE2b feature-to-Rademacher projection builds six 8-bit random-hyperplane LSH tables. For a query film, bucket unions (either exact or Hamming distance one) produce a candidate set; exact sparse cosine rescoring and heap top-k preserve stable vote-count/ID ties. No fake fallback to full scan is used to inflate recall. Build time and exact/approximate p50 and p95 latency, mean candidate count/fraction, and exact-neighbor recall@10 are reported on 100 reproducibly selected movies. Queries without positive exact neighbors are explicitly excluded from recall. CI uploads the report against real TMDB vectors.

This measures agreement with the exact content recommender, not human relevance, and is not a FAISS/MiniLM ANN benchmark. At a catalog of hundreds of movies, Python hashing and multiprobe overhead can exceed exact scan cost; the experiment never silently changes production ranking. Determinism and identical-vector recall are tested on fixtures.

## Measured comparison on 638 real movies

| Method | Recall@10 vs exact | Mean candidate fraction | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: |
| Exact scan | 100% | 100% | 1.522 | 1.801 |
| Exact LSH buckets | 6.23% | 2.55% | 0.164 | 0.260 |
| One-bit multiprobe | 34.30% | 20.61% | 0.458 | 0.627 |

100 sampled queries, seed 42, 6 bands × 8 bits, 79.47 ms index build. [CI run](https://github.com/Voltrezzz/Cinemind/actions/runs/51788717517) and [machine-readable report](evaluation/phases-20-24-release.json). The latency reduction on this runner is not worth the recall loss for the current catalog: keep exact retrieval in production. Results are single-run measurements, not an SLA or user relevance metric.
