# Phase 5 - Retrieval-grounded explanations

## How it works

The selected movie and its top-ranked neighbors are retrieved from the same source catalog. Each neighbor receives a structured `explanation` from the same normalized TF-IDF vectors used to rank it. There is no extra model call, and no generated claim about a movie's plot, mood, quality, cast, or director.

```text
Catalog records -> TF-IDF retrieval -> top-k movie IDs and cosine scores
                                          |
                                          v
                           Shared features + exact catalog excerpts
                                          |
                                          v
                              Expandable recommendation evidence
```

The cosine score is the sum of dot products for shared genre and plot features. `genre_contribution` and `plot_contribution` expose these portions (rounded to six decimals); their sum equals the similarity within rounding error. The UI reports each as a share of the total. This is an attribution of the algorithm's score, not a measure of the fraction of the story that is identical. A displayed 25% similarity means a cosine score of approximately 0.25, not a 25% likelihood of enjoying the movie.

Each `sources` entry identifies the movie by ID, title and source (`demo` or `tmdb`) with a literal excerpt of its synopsis, up to 180 characters. When possible the excerpt is centered on the most influential shared plot term. Genre-only matches do not claim shared plot words; missing synopses are omitted from the visible evidence. The snippets may end mid-sentence, because they are literal excerpts rather than generated summaries.

## Personal recommendations

The Phase 4 ranking formula is unchanged. The explanation includes up to two positive and two negative nonzero contributions, sorted by magnitude within each direction. Each carries the user's actual rating or watchlist state and the pairwise catalog evidence. Negative evidence labels a ranking penalty, never a recommendation to watch that particular disliked film. If there are no overlapping signals, the interface identifies catalog rating and popularity as the remaining basis for ranking. Cold-start results have no profile evidence.

The static preview reuses Python-exported evidence for its browser-only personalization ranking. It never sends ratings or queries to an LLM service. The real-data API uses the same evidence builder directly against its current catalog.

## What this is and is not

This is retrieval-grounded, extractive explanation, a transparent foundation for retrieval-augmented generation (RAG). It is not an LLM answering arbitrary questions and does not claim to implement generative RAG. The evidence is limited to the metadata already collected. Semantic search continues to show embedding similarity separately and does not claim to explain individual embedding dimensions. A later generative layer would need a provider, grounded prompt and independent fact-checking/evaluation.

## Validation

Tests verify literal excerpts, score decomposition, genre-only matches, missing overviews, positive and negative preference evidence, and browser/Python parity. HTTP integration and independent real-corpus quality evaluation remain pending; the six fictional fixtures are not a realistic quality benchmark. The full app needs TMDB credentials to import real films; the static preview remains clearly labeled fictional data.
