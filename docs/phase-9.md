# Phase 9: offline recommendation evaluation

## Objective

Make comparisons between the upcoming collaborative, matrix-factorization, hybrid and learned ranking models reproducible. This phase does not change the deployed ranking algorithm; it creates the evaluation harness and honest baselines.

## Data and reproducibility

Download `ml-latest-small.zip` from [GroupLens](https://files.grouplens.org/datasets/movielens/ml-latest-small.zip), extract it into `data/` and read the included [dataset license and README](https://files.grouplens.org/datasets/movielens/ml-latest-small-README.html). This is an exploratory development snapshot rather than a stable research benchmark. It is suitable for a noncommercial portfolio experiment; commercial use requires permission. Do not commit the data, ratings, user IDs or derived per-user outputs. The report records SHA-256 fingerprints of the three input CSVs, so changes in the upstream snapshot can be detected. `links.csv` provides an ID bridge for a later TMDB model export. Here the evaluation covers the MovieLens training catalog, not just the smaller public Cinemind snapshot.

```powershell
uv run --no-project python -m cinemind.ranking_evaluation --dataset data/ml-latest-small --output build/evaluation/report.json --k 10
```

In the original Phase 9 run, the **Recommendation evaluation** workflow attempted the official archive, then fell back to a [pinned GitHub mirror with the original usage license](https://github.com/andres-alcala-gtz/movielens/tree/8837c5aba46d0f0d2d86ddcbf79a1f8ad1f70e4c) after TLS verification failed. From Phase 10 onward the workflow directly retrieves that exact pinned revision to keep model comparisons reproducible. Only CSVs and the license are read; no supplied code is executed. The report records the source and file hashes; the mirror is not assumed byte-identical to the current upstream archive. No TMDB token is needed for this offline experiment.

## Protocol

1. Sort ratings by UTC timestamp and select approximate 70% and 85% boundaries; all ratings sharing a boundary timestamp remain on the later side. Train is strictly earlier than validation, which is strictly earlier than test.
2. On validation, rank with train-only history. For a final test comparison, fit history-dependent components on train plus validation and score the later test cohort. Future labels are held by the evaluator, never passed to the fit or rank functions. Future learned ranking models must train/tune on pre-test data only.
3. Candidates are all items observed in the current historical training set (no artificially sampled negatives). Exclude every movie the user rated in history, including low ratings.
4. Relevant items are held-out ratings at least 4 stars. Evaluate warm users with at least five historical ratings and at least one eligible held-out positive. Record excluded positives and user counts; new users and unseen catalog items need a separate cold-start study.
5. Rank deterministic top-K lists with unique item IDs, reject recommendations outside the candidate set or already rated items, macro-average metrics over the same users. Popularity ties use IDs; genre-affinity ties use historical popularity then IDs.

## Baselines

- **Popularity:** count historical MovieLens ratings per item; no TMDB public vote counts or future labels.
- **Genre affinity:** average signed historical preference (`stars - 3`) per genre, score candidate by mean affinity over its genres. No embedding model, plot text or latent factors are claimed here.

Both baselines rank the identical candidate set. The genre model is purposefully simple and independent from the deployed TF-IDF system; it establishes a historical-data baseline, not an evaluation of that production implementation.

## Metrics

| Metric | Interpretation |
| --- | --- |
| Precision@K | Number of unique hits divided by K |
| Recall@K | Fraction of eligible relevant items that appear in top K |
| NDCG@K | Binary discounted gain divided by ideal discounted gain |
| MRR@K | Reciprocal rank of first relevant recommendation, or zero |
| Hit rate@K | Fraction of evaluated users with at least one hit |
| Catalog coverage | Unique recommended items / historical candidate catalog size |

Only observed positive ratings are labeled relevant; unrated items may still be good recommendations. Selection bias, unavailable new movies, temporal drift and uneven user activity limit interpretation. A higher metric is not a calibrated probability of satisfaction. Avoid selecting parameters based on test scores, and compare models on the same snapshot and cohort.

## Observed baseline (2026-12-24)

[Successful CI run](https://github.com/Voltrezzz/Cinemind/actions/runs/51593266685) · [Exact aggregate JSON report](evaluation/phase-9-baseline.json). The official download failed TLS verification in the runner, so the pinned, licensed mirror supplied 100,836 ratings, 9,742 movies, 610 users and 9,734 MovieLens-to-TMDB links. File hashes and provenance are in the report.

| Fold | Evaluated / held-out users | Candidates | Eligible / all held-out positives |
| --- | ---: | ---: | ---: |
| Validation | 14 / 106 | 7,056 | 381 / 7,816 |
| Test | 29 / 96 | 8,187 | 1,125 / 6,402 |

| Test ranker | Precision@10 | Recall@10 | NDCG@10 | MRR@10 | Catalog coverage |
| --- | ---: | ---: | ---: | ---: | ---: |
| Popularity | 0.0862 | 0.0441 | 0.1007 | 0.1425 | 0.0081 |
| Genre affinity | 0.0172 | 0.0010 | 0.0213 | 0.0431 | 0.0209 |

Popularity outperformed the elementary genre-affinity ranker on this test. Genre affinity covered more items, but at lower measured relevance. These are not scores for the live TMDB recommender. The global time cut produces a small warm-user cohort; the sample is not large enough for strong generalization claims. Before tuning learned rankers, add rolling-origin chronological validation to obtain more pre-test queries, while preserving the fixed final test and avoiding cross-user future leakage. Cold-start performance must be reported separately.

## Attribution

F. Maxwell Harper and Joseph A. Konstan (2015), *The MovieLens Datasets: History and Context*, ACM Transactions on Interactive Intelligent Systems 5(4), Article 19. [DOI: 10.1145/2827872](https://doi.org/10.1145/2827872). Dataset courtesy of GroupLens Research at the University of Minnesota; no endorsement is implied.
