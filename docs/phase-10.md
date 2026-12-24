# Phase 10 — item-item collaborative filtering

## Why

Content-based retrieval knows only what movies say about themselves. Collaborative filtering exploits historical audience behavior, discovering films often liked by the same people even when their plot keywords differ. This phase introduces that signal independently; it does not yet combine it with semantic retrieval, matrix factorization, or change the personalized content-ranking formula.

## Algorithm

`cinemind/collaborative.py` builds sparse positive interaction sets (MovieLens ratings at least 4/5): `user → liked items` and `item → users who liked it`. For a seed movie i, traverse its positive user posting list and count each candidate j in those users' liked sets. Let `n_i` and `n_j` be positive audience sizes and `c_ij` the number of shared positive viewers. The association is:

```
cosine(i, j) = c_ij / sqrt(n_i * n_j)
association(i, j) = cosine(i, j) * c_ij / (c_ij + 10)
```

Reject pairs with fewer than five distinct shared viewers, exclude the seed, and sort by descending association, then support, then movie ID. Cosine adjusts for audience size; shrinkage reduces the weight of noisy low-count pairs. The score is not a conditional probability or a correlation of numeric ratings. The model uses a bounded 256-seed cache instead of a dense movie × movie matrix.

For viewer-based offline ranking, accumulate `((rating - 3) / 2) * association` over historical rated seeds. Negative ratings reduce scores for co-liked items, neutral ratings have no effect. Exclude all rated movies, rank via a bounded top-K heap with historical popularity and movie ID tie-breaks. Unmapped or unrated seeds contribute nothing; the ranker can fall back to popularity. Fitting receives only pre-fold historical ratings, never future labels.

## Real site and data lifecycle

1. The release job fits the production aggregate model on the pinned licensed MovieLens development snapshot used in Phase 9. It intersects `links.csv` with the real TMDB IDs, dropping all ambiguous duplicate provider mappings rather than combining ratings from uncertain identities.
2. Only up to 12 high-support neighbors per mapped movie, their normalized association and aggregate co-like counts, plus metadata and dataset fingerprints, are exported. No user IDs, per-user histories or raw ratings are published. Public UI renders up to six neighbors under **Often liked together**. Uncovered movies omit the section without fake results. MovieLens covers historical films only; recent/regional catalog titles may have no matching evidence.
3. The original MovieLens usage license is distributed alongside the transformed data, linked in the dialog and attributed to GroupLens. This is a noncommercial portfolio experiment, not an endorsement. See [Phase 9 data terms](phase-9.md). Production uses all available historical data after the separate chronological evaluation; benchmark scores never use the production fit.

The GitHub Pages implementation is batch-trained and browser-read-only. The local FastAPI interface remains content-based, and browser preferences do not become shared training data. Phase 12 will integrate the collaborative signal with content ranking; live collaborative learning would require consent, a persistent backend and sufficient interactions.

[Release verification](https://github.com/Voltrezzz/Cinemind/actions/runs/51594828027): 635 real TMDB records, 226 unambiguous MovieLens mappings, and 190 catalog movies with at least one supported audience association. Chromium verified the actual aggregate section, license link and recommended-film navigation; the release completed successfully. Coverage is not universal: titles without enough historical overlap do not display audience matches.

## Evaluation

The [chronological benchmark](phase-9.md) applies the same candidate universe, metrics and eligibility rules to all three rankers. Parameters (positive threshold 4, five shared users, shrinkage 10) were fixed before test inspection. CI downloaded the very same pinned mirror revision used for Phase 9 and verified identical input fingerprints. [Successful benchmark run](https://github.com/Voltrezzz/Cinemind/actions/runs/51594828149) · [Versioned aggregate report](evaluation/phase-10-collaborative.json).

| Test ranker | Precision@10 | Recall@10 | NDCG@10 | MRR@10 | Hit rate@10 | Coverage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Popularity | 0.0862 | 0.0441 | 0.1007 | 0.1425 | 0.2414 | 0.0081 |
| Genre affinity | 0.0172 | 0.0010 | 0.0213 | 0.0431 | 0.0690 | 0.0209 |
| Item collaborative | 0.1276 | 0.0506 | 0.1321 | 0.2139 | 0.4483 | 0.0126 |

Collaborative filtering improves offline NDCG@10 by approximately 31.2% relative to the popularity baseline on this fixed 29-user test cohort; validation has 14 eligible users and NDCG@10 of 0.2301 for collaborative versus 0.0839 for popularity. These are measured exploratory results, not representative production accuracy or statistical significance. The earlier plan to extend pre-test coverage with rolling chronological validation remains important for learned ranking.

## Tests

Unit tests cover exact normalized similarity, support threshold, out-of-catalog and cold items, signed feedback, deterministic ties, exclusion of seen films, ambiguous provider links, and aggregate-only export. Browser adapter tests reject unsupported/missing mappings, and real-catalog Chromium smoke verifies the audience section, license link and navigation to a recommended film.
