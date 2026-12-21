# Phase 3 — Semantic movie discovery

Traditional keyword search matches the exact text of a movie title or plot. Semantic search embeds both the user's description and each movie's metadata into a shared dense vector space, allowing paraphrases to retrieve related movies without requiring the same words.

```text
Movie title + genres + plot ──> MiniLM ──> normalized embeddings
                                                 |
                                                 v
User description ────────────> MiniLM ──> FAISS cosine retrieval
                                                 |
                                                 v
                                            top-k movies
```

## Backend

The optional Python stack uses Sentence Transformers and the pretrained `sentence-transformers/all-MiniLM-L6-v2` model. The encoder returns a fixed-size embedding rather than a generated answer. FAISS IndexFlatIP ranks by inner product on L2-normalized vectors, which is equivalent to cosine similarity. The exact flat index does not require training and provides a baseline for future approximate indexes.

The model is loaded lazily. Catalog vectors are cached in memory; the index is rebuilt if movie text, genre, ID, or catalog membership changes. The database is still the authoritative source. The catalog snapshot keeps fictional and real records separate, preferring TMDB in automatic mode when imported.

The query returns a similarity score, not a probability of enjoyment. Top-k ranking can return weak matches; no relevance threshold has yet been calibrated.

## Public preview

GitHub Pages is static hosting, so it cannot execute the Python endpoint. The public demo instead loads Transformers.js 3.8.1 and the compatible Xenova/all-MiniLM-L6-v2 ONNX checkpoint on the first AI search. It embeds the fictional catalog and query in the browser using mean pooling and normalized vectors, then ranks with exact cosine similarity in JavaScript. The model files are downloaded from public model/CDN hosts; text inference runs on the user's device. The quantized checkpoint may produce slightly different scores than the full Python model.

This is real embedding inference when the model downloads successfully. If downloads or browser inference fail, the UI reports the failure and ordinary title/keyword search remains available. There is no undisclosed mock or lexical fallback in the AI search.

## Evaluation

Run `uv run --extra semantic python -m cinemind.semantic_evaluation` after installing the optional extra. This compares semantic retrieval against a literal word-overlap baseline on four hand-labeled natural-language queries over six fictional movies. It reports Precision@2, Recall@2 and MRR@2. This small diagnostic is not evidence of production accuracy. The full Python model was not available in the local build environment; the core tests use explicit injected fixture encoders to check vector math and cache invalidation.

## Technical references

- [Sentence Transformers model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)
- [FAISS inner product and cosine similarity](https://github.com/facebookresearch/faiss/wiki/MetricType-and-distances)
- [Transformers.js version 3.8.1](https://huggingface.co/docs/transformers.js/v3.8.1/en/installation)
- [ONNX browser model](https://huggingface.co/Xenova/all-MiniLM-L6-v2)
