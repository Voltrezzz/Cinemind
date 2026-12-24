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

## Evaluation and tests

Compare the historical learned user vectors and the separate fold-in scorer with the identical chronological popularity, genre affinity and item-collaborative baselines. The evaluation uses the entire known historical candidate catalog and the fixed 29-user final test cohort, not the smaller TMDB-mapped public subset. Fold-in uses frozen factors fitted from historical data and only pre-cutoff viewer ratings; its warm-user experiment is not a systematic cold-start evaluation. Fixed parameters are not tuned on test results.

Tests verify reproducible learning on observed ratings, exclusion of seen items, numerical ridge solution, signed local preferences, support thresholds, Python/JavaScript parity, and item-only export. Chromium checks the real catalog, the cold-profile message, rating workflow, learned ranking, license and mobile sizing. Real benchmark and release results will be added after CI.
