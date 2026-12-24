# Phase 12 — validation-calibrated multi-signal hybrid

The earlier content affinity, item-item collaborative, and matrix factorization mechanisms are independent. The hybrid engine combines them with popularity without requiring every movie or viewer to have all signals. It is a score-fusion recommender, not the forthcoming supervised learning-to-rank model.

## Signals and normalization

| Channel | Model | Normalization |
| --- | --- | --- |
| Content | Signed affinity to earlier preferences using normalized genre sets (offline) or existing plot/genre TF-IDF cosine (Pages) | `0.5 + 0.5 × score / max_abs_score` within the unseen catalog |
| Collaborative | Signed sum of shrinkage-regularized item co-like associations, using up to 64 supported edges per seed | Same signed normalization; zero overlap is neutral |
| Matrix | Frozen item factors and locally fitted ridge profile (minimum two supported explicit ratings; minimum ten historical ratings per factor) | Within-profile ascending midrank percentile among supported unseen items; ties share their mean rank |
| Popularity | Historical interaction counts (offline) or real TMDB vote counts (Pages) | `log(1 + count) / log(1 + maximum_count)` |

Deactivate globally unavailable/constant signed or matrix channels, and renormalize only the remaining positive weights. For an individually unsupported candidate in an otherwise active channel, use neutral `0.5`, explicitly not an estimate of user satisfaction. No candidate is dropped simply because MovieLens lacks evidence. A profile without effective preference signals ranks by popularity alone. Negative feedback reduces signed content/collaborative affinity, while the matrix model fits explicit ratings. Saved-but-unrated titles provide a weak positive content/audience signal on Pages, but never train the factor profile. Already rated/watchlisted films are excluded. Sorting ties break by historical count and ID. The Python ranker uses a top-K heap; the browser sorts its smaller static catalog.

The fusion score is a relative ranking value, not an enjoyment probability. Card explanations name supported positive normalized signals rather than inventing individual audience preferences or plot claims.

## Validation-only calibration and leakage controls

The global ~70/15/15 chronological split from Phase 9 is unchanged. Divide the pre-test timeline into three rolling label windows with approximate start positions at 40%, 55% and 70% of all ratings, ending at the final test boundary. Derive boundaries using only train and validation timestamps. For each window, train the collaborative and factor models strictly on preceding ratings; eligibility and complete candidate universe follow the existing benchmark. Label windows do not overlap, though a user may appear in more than one window. Generate the feature rows once per query and evaluate seven predeclared, positive, normalized weight vectors against that query. Choose the highest query-weighted mean NDCG@10 across windows, breaking exact ties by declared order. The fixed final test labels are not passed to calibration. The final benchmark refits using train plus validation and compares the frozen hybrid to unchanged baselines. The last rolling tuning window overlaps the original validation fold, so its score is not an independent evaluation. The test cohort is still small, and previously reported test results remain visible; do not treat this as a new blind external study.

`export_hybrid.py` independently calibrates from train and validation only during the production release and exports selected weights, aggregate trial summaries, window counts, and dataset fingerprints. It does not evaluate the final test. Production item parameters are fitted separately on the available historical snapshot. The same pinned MovieLens input supports both release and benchmark; only aggregate item edges and supported item parameters are public, never rating histories or historical user factors. The original dataset license and attribution accompany the transformation. Public browser ranking retains preferences locally.

## Deployment/benchmark differences and test plan

The offline corpus has MovieLens genre labels and historical rating counts, whereas the static TMDB catalog uses plot/genre TF-IDF and TMDB vote counts. Offline co-like edges are truncated to 64 per seed over the historical candidate universe; public edges are computed within the mapped TMDB subset. The normalization, feature-availability logic, bounded edge limit, selected weights and fusion are shared; dataset coverage, item metadata and candidate universes differ. Consequently the offline metrics validate the protocol and proxy hybrid, not the exact production ranking on all TMDB movies. The legacy local FastAPI server remains content-based until model serving is implemented.

The default real-catalog **For you → Hybrid recommendations** option retains Content taste and Learned audience taste for comparison. Test signed and tie-aware normalization, global channel abstention, per-candidate neutral missing evidence, validation-only selection and deterministic cross-runtime numerical parity. Real Chromium smoke verifies cold start, existing content/latent modes, hybrid ranking after actual ratings, seen-item exclusion, license attribution and mobile layout.

## Measured benchmark results

[Successful real benchmark](https://github.com/Voltrezzz/Cinemind/actions/runs/51603542104) · [Versioned JSON report](evaluation/phase-12-hybrid.json). The same dataset hashes and 29-user final test cohort as earlier phases were used. Rolling calibration evaluated 22, 22 and 14 eligible user-window cases (58 queries total, not necessarily distinct users). Its best fixed weight vector achieved pre-test mean NDCG@10 0.2088: content 0.10, item collaborative 0.75, matrix 0.05, popularity 0.10. No final test metric was used for this selection.

| Ranker (fixed final test) | Precision@10 | Recall@10 | NDCG@10 | MRR@10 | Hit rate@10 | Coverage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Popularity | 0.0862 | 0.0441 | 0.1007 | 0.1425 | 0.2414 | 0.0081 |
| Item collaborative | 0.1276 | 0.0506 | 0.1321 | 0.2139 | 0.4483 | 0.0126 |
| Matrix fold-in | 0.0828 | 0.0152 | 0.0862 | 0.1440 | 0.3103 | 0.0175 |
| Hybrid (frozen) | 0.1310 | 0.0515 | 0.1366 | 0.2199 | 0.4483 | 0.0131 |

The hybrid improved offline NDCG@10 by about 3.4% relative to the existing collaborative ranker and 35.7% relative to popularity, while hit rate remained identical to collaborative and coverage grew slightly. This small exploratory improvement is not established statistical significance, a production accuracy percentage, or proof that hybrid is universally superior. In the original validation window the hybrid scored 0.2235 versus 0.2301 for collaborative. The rolling pooled result is the selection objective, not an independently held-out metric.

The [release verification](https://github.com/Voltrezzz/Cinemind/actions/runs/51603541912) independently derived the same weight vector without evaluating final-test labels. It produced 634 TMDB movies, 190 movies with supported co-like associations and 198 supported latent-factor movies, and passed 74 Python and 14 JavaScript tests, container and frontend builds, and real Chromium cold-start, post-rating hybrid, exclusion, attribution and mobile-layout checks.
