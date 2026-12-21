# Phase 2 — How recommendations work

## Pipeline

```text
Selected movie + same-source catalog
        |
        v
Tokenize plot + categorical genre features
        |
        v
Fit TF-IDF weights across catalog documents
        |
        v
L2-normalize each sparse vector
        |
        v
Score seed against other movies with cosine similarity
        |
        v
Positive scores only, top-k + shared feature evidence
```

## What TF-IDF means

For a feature t and movie document d:

- Term frequency: TF(t,d) = 1 + ln(count(t,d)).
- Smoothed inverse document frequency: IDF(t) = ln((1 + N)/(1 + df(t))) + 1; N is the movie count and df is the number of movies containing the feature.
- Weight = TF × IDF; genre features receive an additional factor of 2 before vector normalization.

Only observed features are stored in each dictionary. Case folding, tokenization and a small stopword list remove some common noise. Genres are separate features (e.g. science fiction is one category). The title and rating are excluded from the feature vector; vote count breaks exact ranking ties only.

Cosine similarity is the dot product of unit-length vectors. Identical non-empty vectors score 1; disjoint vectors score 0. The score is **not a probability that a person will like a movie**. Explanations come from shared genres and plot features ranked by their contribution to the dot product, not from a language model.

## Benchmark

Run `python -m cinemind.evaluation` or `uv run python -m cinemind.evaluation`.

The benchmark uses six fictional demo movies and three hand-judged seed queries. It compares TF-IDF ranking against ranking by total vote count, excluding the seed. Each method is evaluated at k=2.

| Metric | TF-IDF | Popularity |
|---|---:|---:|
| Mean Precision@2 | 0.667 | 0.333 |
| Mean Recall@2 | 1.000 | 0.333 |
| Mean Reciprocal Rank@2 | 1.000 | 0.333 |

Precision@k = relevant retrieved / k (unfilled slots count as misses). Recall@k = relevant retrieved / all labeled relevant. Reciprocal rank = 1 / first relevant position, or zero if absent; MRR averages it over the seeds.

For example, selecting the fictional **The Last Signal** retrieves **Beyond the Dunes** and **Midnight Archive**, which share speculative and mystery-related genre features.

These examples establish that the pipeline executes and ranks a few deliberately related records. They are **not a held-out evaluation**, are too small to generalize, and use no user behavior labels. A future benchmark should import a real movie corpus, build a larger independent relevance set, and compare multiple ranking methods.

## Engineering decisions

- The recommender is implemented from first principles using Python dictionaries instead of scikit-learn, making the feature math testable without third-party packages. Scikit-learn can become an optional implementation when dependencies are available.
- No all-pairs similarity matrix is allocated. Each request loads the relevant source catalog and refits vectors, then scans each candidate to calculate similarity. For D non-zero feature occurrences in the corpus, fitting takes O(D) expected time and memory; scoring is linear in the sparse features inspected, and sorting positive candidates takes O(N log N) worst case.
- A production implementation should cache a versioned feature index after imports, use a heap or top-k vector retrieval, and evaluate latency and ranking quality on a real corpus.
- A movie with no usable content features returns an empty recommendation list; popularity is only a benchmark, not an undisclosed fallback.
- This is content-based retrieval, not personalization, collaborative filtering, semantic embeddings, LLM generation, or RAG.
