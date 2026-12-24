# Phase 11 — biased matrix factorization and local viewer fold-in

## Problem

Item co-like retrieval needs repeated audience overlap. A latent-factor model learns compact continuous movie and user representations from observed ratings instead. It can share statistical structure across films even without direct exact co-like edges. This is explicit-rating matrix factorization, not an LLM, semantic embedding model, or deep neural network.

## From-scratch training

`cinemind/matrix_factorization.py` stores the sparse observed rating triples rather than filling a dense user-by-movie matrix. For each rating `r_ui`, estimate

```
prediction(u, i) = mean + user_bias[u] + item_bias[i] + dot(user_vector[u], item_vector[i])
error = r_ui - prediction(u, i)
```

Optimize regularized squared rating error with stochastic gradient descent. Each step updates both bias terms and both latent vectors with the original factor values and L2 regularization. Use seeded initialization and per-epoch shuffling; 16 factors, 15 epochs, learning rate 0.015, regularization 0.04 and seed 42 were fixed before evaluating the held-out final test. Missing values are never treated as ratings of zero. Training cost is `O(epochs × observed ratings × factors)`; model memory is `O((users + items) × factors + observed ratings)` during training. Initial/final *training* RMSE is reported only as an optimization diagnostic, not held-out ranking quality.

## New viewer inference without training-user vectors

Train on the full pinned historical dataset for the deployment artifact (separate from the pre-fold evaluation fits). Map unambiguous MovieLens IDs to the imported TMDB catalog and publish only item bias, item vector and aggregate rating count for mapped items with at least 10 historical ratings. The source fingerprint, model configuration, GroupLens attribution and original data license travel with the transformed artifact; individual training user vectors, IDs, ratings and histories are never exported. These filters are not a formal differential-privacy guarantee.

The **For you → Learned audience taste** option infers a new user's intercept and latent factor vector from their own locally stored star ratings. With fixed item vectors `q_i`, biases `b_i` and mean `mu`, create design rows `x_i = [1, q_i]`, targets `y_i = r_i - mu - b_i` and solve the regularized normal equations

```
(X^T X + lambda I) w = X^T y
```

using Cholesky factorization, forward substitution and backward substitution. `lambda = 1` keeps the system positive definite and regularizes sparse preferences. The first component of `w` is a viewer bias and the remaining components are the taste vector. It takes at least two matched star ratings to enable ranking; watchlists without ratings, unmapped movies and absent factors do not train the viewer vector. All rated or watchlisted films are excluded from results. No preferences are uploaded and no fabricated result is returned for an unsupported profile. The existing content taste option remains available. Scores rank items, not a calibrated satisfaction probability.

With `d` factors, `m` matched ratings and `n` supported candidates, fold-in costs `O(m d² + d³)` followed by `O(nd + n log n)` browser ranking. The backend benchmark uses a top-K heap for candidate scoring. The local FastAPI interface remains content-based until model-serving integration is selected; the public Pages implementation is static, with on-device fold-in only.

The [release verification run](https://github.com/Voltrezzz/Cinemind/actions/runs/51596464554) fitted 16 factors on all 100,836 historical ratings, attached 198 supported item vectors to 633 imported TMDB movies, and preserved the 190 supported co-like associations. Aggregate-only export and the actual cold-profile, local rating, learned recommendation and mobile flows passed. The release training RMSE was 1.0425 → 0.7516; it uses more history than the chronological test fit and is not held-out error.

## Evaluation and tests

Compare the historical learned user vectors and the separate fold-in scorer with the identical chronological popularity, genre affinity and item-collaborative baselines. The evaluation uses the entire known historical candidate catalog and the fixed 29-user final test cohort, not the smaller TMDB-mapped public subset. Fold-in uses frozen factors fitted from historical data and only pre-cutoff viewer ratings; its warm-user experiment is not a systematic cold-start evaluation. Fixed parameters are not tuned on test results.

Tests verify reproducible learning on observed ratings, exclusion of seen items, numerical ridge solution, signed local preferences, support thresholds, Python/JavaScript parity, and item-only export. Chromium checks the real catalog, the cold-profile message, rating workflow, learned ranking, license and mobile sizing.

## Observed benchmark

[Successful CI run](https://github.com/Voltrezzz/Cinemind/actions/runs/51596464568) · [Versioned aggregate JSON](evaluation/phase-11-matrix.json). Input fingerprints and cohort sizes match Phases 9–10 (100,836 total ratings, 29 eligible final test users, 8,187 final test candidate movies). The fitted model for the test fold used 85,710 pre-cutoff interactions.

| Test ranker | Precision@10 | Recall@10 | NDCG@10 | MRR@10 | Hit rate@10 | Coverage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Popularity | 0.0862 | 0.0441 | 0.1007 | 0.1425 | 0.2414 | 0.0081 |
| Item collaborative | 0.1276 | 0.0506 | 0.1321 | 0.2139 | 0.4483 | 0.0126 |
| Biased matrix factorization | 0.0207 | 0.0067 | 0.0183 | 0.0397 | 0.1724 | 0.0051 |
| Matrix fold-in | 0.0828 | 0.0152 | 0.0862 | 0.1440 | 0.3103 | 0.0175 |

Initial/final training RMSE for the final fit was 1.0316 → 0.7491. That shows the squared-error training objective decreased; it is neither held-out RMSE nor proof that top-K quality improved. Indeed, collaborative filtering remains the best measured test ranker and the explicit-rating models rank worse than popularity by NDCG@10. Fold-in yields more catalog coverage than the collaborative and popularity baselines, at lower NDCG. On validation, NDCG@10 was 0.0244 (trained user factors) and 0.0434 (fold-in), compared with 0.2301 for collaborative filtering. The ranking and squared-error objectives are different; selection bias, small cohort and rating scale preferences all complicate interpretation. The learned option is experimental, not a replacement for the existing content recommendations. Future hybrid weight selection must use validation/rolling pre-test cohorts, not these final test scores.
