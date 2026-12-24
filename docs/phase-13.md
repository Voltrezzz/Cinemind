# Phase 13: supervised pairwise learning to rank (A5)

## Motivation

The Phase 12 hybrid chooses among seven fixed positive weight vectors. This phase introduces a trained linear ranking model: learn coefficients from pairwise preferences using a differentiable logistic loss. The feature extractor, candidate universe and evaluation protocol are deliberately retained so comparisons remain meaningful. The model is a RankNet-style linear scorer, not a neural network, LambdaMART, or probability calibration model.

## Data flow and feature contract

1. Reuse the three disjoint pre-test label windows from Phase 12. Fit item associations and matrix factors from ratings strictly preceding each window; build feature rows using only that user's history at that time. Labels are future ratings of at least four stars within the window. Never train on the frozen test window.
2. Each query has up to 32 seeded-sampled eligible positives. Contrast each with up to 8 hard candidates from a fixed equal-weight fusion and 8 uniformly sampled remaining candidates, excluding all known positives for that window. These other candidates may be unobserved rather than disliked; this is weak implicit ranking supervision, not confirmed negative preference. Pair storage is bounded by 512 pairs per query.
3. Each candidate has six numeric features: four centered normalized signals (content, collaborative, matrix, popularity, each in [-0.5, 0.5]) and two binary indicators of available candidate-specific audience/latent evidence. Missing scores map to zero centered value. Fully unavailable channels are neutral, not invented positive or negative evidence. The model can learn negative coefficients.
4. Predict a scalar utility `s(x) = w dot x`. The target pair is represented as `d = x_positive - x_other`, with loss `log(1 + exp(-w dot d))`. Average within each query, then across queries, and add `0.01 * ||w||^2 / 2`. This equal-query weighting prevents highly active users from dominating solely through pair count. Train from zero weights with 100 deterministic full-batch gradient steps (step size 0.5, seed 2026 for sampling), using stable softplus and sigmoid arithmetic. Hyperparameters are fixed before the evaluation, not tuned on final test metrics.
5. Freeze the coefficients after pre-test training. Refit the underlying item models on the train + validation history, then compare the learned ranker on the unchanged final full-candidate test. No learned-ranker validation metric is reported because the original validation fold supplied training labels. The same rolling windows can simultaneously calibrate the fixed hybrid without refitting their feature generators.

## Production serving and privacy

The existing release job independently derives the coefficients using the pinned MovieLens corpus and only the pre-test windows for the ranking head. The exported item factors and associations are trained separately using the full historical snapshot. Public catalog JSON contains just the six coefficients, ordered feature schema, objective diagnostics, query/pair counts, immutable dataset fingerprints and attribution, alongside the existing aggregate item parameters. No per-user training rows, pairs or individual historical rating vectors are exported. The browser derives scores against its local preferences and live TMDB catalog; already rated/saved titles stay excluded, including with no audience data. Cold profiles explicitly use popularity rather than the learned head. Scores are not probabilities of enjoyment. Reasons report the strongest positive linear terms, including evidence indicators where appropriate; they are not causal explanations.

Choose **For you > Learning to rank (experimental)** to compare it with the default hybrid. This mode does not require a new user account or API key. The local FastAPI app has not yet gained the model-serving path; this release targets the public Pages catalog.

## Validation and limitations

- Verify deterministic fits, objective decrease, bounded contrast examples, neutral missingness, cold fallback, final-test-label invariance and full candidate evaluation. Compare browser and Python vectors/scores numerically. Browser smoke checks the actual published catalog, including cold start, post-rating ranking, exclusion, attribution and mobile layout.
- The training objective is pairwise logistic loss, not NDCG directly. Lower training loss is not evidence of better ranking quality. The fixed benchmark is small and has previously been inspected; report all outcomes, including underperformance. Do not interpret an observed test difference as statistical significance or production accuracy.
- As in Phase 12, MovieLens genre cosine and historical popularity are proxies for production TMDB plot/genre TF-IDF and vote counts. Public mapped movie coverage and candidate pools differ; there is no live user A/B test. Global learned coefficients are intentionally simple and interpretable but do not capture nonlinear feature interactions or per-user weighting.

Run `python -m cinemind.ranking_evaluation --dataset PATH_TO_MOVIELENS --output build/evaluation/report.json --k 10` to obtain aggregate metrics. CI pins and fingerprints the source dataset and retains the report artifact. Results will be recorded here after the independent benchmark completes.
