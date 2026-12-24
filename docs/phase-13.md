# Phase 13: supervised pairwise learning to rank (A5)

## Motivation

The Phase 12 hybrid chooses among seven fixed positive weight vectors. This phase introduces a trained linear ranking model: learn coefficients from pairwise preferences using a differentiable logistic loss. The feature extractor, candidate universe and evaluation protocol are deliberately retained so comparisons remain meaningful. The model is a RankNet-style linear scorer, not a neural network, LambdaMART, or probability calibration model.

## Data flow and feature contract

1. Reuse the three disjoint pre-test label windows from Phase 12. Fit item associations and matrix factors from ratings strictly preceding each window; build feature rows using only that user's history at that time. Labels are future ratings of at least four stars within the window. Never train on the frozen test window.
2. Each query has up to 32 seeded-sampled eligible positives. In version 2, contrast each with up to 32 **uniformly sampled** remaining candidates, excluding all known positives for that window. These other candidates may be unobserved rather than disliked; this is weak implicit ranking supervision, not confirmed negative preference. Pair storage is bounded by 1,024 pairs per query. This replaces v1's deliberately biased hard-candidate sampling.
3. Each candidate has six numeric features: four centered normalized signals (content, collaborative, matrix, popularity, each in [-0.5, 0.5]) and two binary indicators of available candidate-specific audience/latent evidence. Missing scores map to zero centered value. Fully unavailable channels are neutral, not invented positive or negative evidence. Version 2 constrains the four signal coefficients to be nonnegative, so increased normalized affinity cannot decrease a score while other inputs remain fixed. The two support-indicator coefficients remain signed.
4. Predict a scalar utility `s(x) = w dot x`. The target pair is represented as `d = x_positive - x_other`, with loss `log(1 + exp(-w dot d))`. Average within each query, then across queries, and add `0.01 * ||w||^2 / 2`. This equal-query weighting prevents highly active users from dominating solely through pair count. Train from zero weights with 100 deterministic full-batch projected gradient steps (step size 0.5, seed 2026 for sampling), using stable softplus and sigmoid arithmetic. Clip the first four coefficients to zero when negative. Hyperparameters were fixed before the v2 run; v1's test failure had already been observed, so the re-used final test is exploratory, not an untouched external holdout.
5. For a pre-test diagnostic, train a separate head using the first two rolling windows and measure its full-candidate ranking on the last rolling window, also comparing popularity. Refit the frozen production/evaluation head using all three pre-test windows. Refit the underlying item models on the train + validation history, then compare the learned ranker on the unchanged final full-candidate test. No diagnostic is used for hyperparameter selection. The same rolling windows can simultaneously calibrate the fixed hybrid without refitting their feature generators.

## Production serving and privacy

The existing release job independently derives the coefficients using the pinned MovieLens corpus and only the pre-test windows for the ranking head. The exported item factors and associations are trained separately using the full historical snapshot. Public catalog JSON contains just the six coefficients, ordered feature schema, objective diagnostics, query/pair counts, immutable dataset fingerprints and attribution, alongside the existing aggregate item parameters. No per-user training rows, pairs or individual historical rating vectors are exported. The browser derives scores against its local preferences and live TMDB catalog; already rated/saved titles stay excluded, including with no audience data. Cold profiles explicitly use popularity rather than the learned head. Scores are not probabilities of enjoyment. Reasons report the strongest positive linear terms, including evidence indicators where appropriate; they are not causal explanations.

Choose **For you > Learning to rank (experimental)** to compare it with the default hybrid. This mode does not require a new user account or API key. The local FastAPI app has not yet gained the model-serving path; this release targets the public Pages catalog.

## Validation and limitations

- Verify deterministic fits, objective decrease, bounded contrast examples, neutral missingness, cold fallback, final-test-label invariance and full candidate evaluation. Compare browser and Python vectors/scores numerically. Browser smoke checks the actual published catalog, including cold start, post-rating ranking, exclusion, attribution and mobile layout.
- The training objective is pairwise logistic loss, not NDCG directly. Lower training loss is not evidence of better ranking quality. The fixed benchmark is small and has previously been inspected; report all outcomes, including underperformance. Do not interpret an observed test difference as statistical significance or production accuracy.
- As in Phase 12, MovieLens genre cosine and historical popularity are proxies for production TMDB plot/genre TF-IDF and vote counts. Public mapped movie coverage and candidate pools differ; there is no live user A/B test. Global learned coefficients are intentionally simple and interpretable but do not capture nonlinear feature interactions or per-user weighting.

Run `python -m cinemind.ranking_evaluation --dataset PATH_TO_MOVIELENS --output build/evaluation/report.json --k 10` to obtain aggregate metrics. CI pins and fingerprints the source dataset and retains the report artifact.

## Failed exploratory experiment (v1)

[Benchmark run](https://github.com/Voltrezzz/Cinemind/actions/runs/51606500585) and [aggregate v1 report](evaluation/phase-13-ltr-v1.json): 58 queries, 15,952 pairs, objective 0.6931 to 0.6362, but zero relevant hits in final top-10 rankings (NDCG@10 0.0000 versus hybrid 0.1366). The head learned negative collaborative, matrix and popularity coefficients. Hard negatives selected by a fixed existing ranker may have been plausibly relevant but unobserved; oversampling them likely biased the pair contrast, although this is not proven causally. This is a failed quality experiment, not an improvement. Its source and measured result remain in Git history. The v2 revision removes preferential hard sampling, imposes monotonic signal coefficients and adds the earlier-window diagnostic. Because v1 final-test metrics were visible before redesign, interpret the next comparison as repeated exploratory evaluation; use a new external cohort before any generalization claim.

## Measured version 2 results

[Successful v2 benchmark](https://github.com/Voltrezzz/Cinemind/actions/runs/51607389210) and [versioned aggregate report](evaluation/phase-13-ltr-v2.json). Pinned dataset: 100,836 ratings, 9,742 films, 610 historical users. The earlier-window diagnostic trained on 24,704 contrast pairs across 44 user-window queries; the 14-query last pre-test window gave NDCG@10 0.1240 versus 0.0839 for popularity (recall 0.0553 versus 0.0792). No hyperparameter was selected using this diagnosis.

The refit head used 31,904 pairs across all 58 user-window queries, reducing the regularized training loss from 0.6931 to 0.4953. Ordered coefficients: content 0.8356, collaborative 0.2740, matrix 0.6530, popularity 0.7145, collaborative-evidence 1.2145, latent-evidence 0.3744. These are unconstrained-scale coefficients (the first four nonnegative), not percentages or probabilities. The same 29-user final cohort and 8,187 historical candidates yielded:

| Model | Precision@10 | Recall@10 | NDCG@10 | MRR@10 | Hit rate@10 | Coverage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Popularity | 0.0862 | 0.0441 | 0.1007 | 0.1425 | 0.2414 | 0.0081 |
| Item collaborative | 0.1276 | 0.0506 | 0.1321 | 0.2139 | 0.4483 | 0.0126 |
| Fixed hybrid | 0.1310 | 0.0515 | 0.1366 | 0.2199 | 0.4483 | 0.0131 |
| LTR v1 (failed, exploratory) | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0128 |
| LTR v2 (monotone) | 0.1483 | 0.0491 | 0.1573 | 0.2425 | 0.4483 | 0.0151 |

V2 NDCG@10 increased by 15.2% relative to fixed hybrid and 56.3% relative to popularity. Precision and MRR improved relative to hybrid, while recall declined and hit rate did not change. The pre-test diagnostic is also better than popularity on NDCG but worse on recall. These are exploratory offline proxy results, not statistically established improvement or independent confirmation; v1 failure informed v2 design and test cohort was reused. Retain the existing hybrid as the public default.

The [successful v2 release](https://github.com/Voltrezzz/Cinemind/actions/runs/51607389150) independently refit the same six coefficients using only rolling pre-test labels. It passed 80 Python and 16 JS tests, frontend and Docker builds, and Chromium checks on the actual 634-film TMDB static catalog, including popularity cold start, post-rating learned inference, seen-item exclusion, attribution and mobile layout. GitHub Pages deployment succeeded.
