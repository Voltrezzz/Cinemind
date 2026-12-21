# Cinemind — Development Progress

## Phase 1: Catalog foundation

- [x] Create project structure and dependency configuration.
- [x] Implement relational movie and genre schema with SQLite and PostgreSQL adapter.
- [x] Implement repeatable TMDB import from discover/search APIs.
- [x] Implement title/description search, genre/year/rating filtering, sort and pagination.
- [x] Add FastAPI routes and lightweight browse interface.
- [x] Add fictional demo dataset, setup documentation and automated tests.
- [x] Pass 10 core tests with Python 3.14, including mocked TMDB import and SQLite query tests.
- [x] Verify Python compilation, JavaScript syntax, repeated demo seeding and catalog search.
- [ ] Verify live TMDB import with an actual user-provided API token.
- [ ] Install project dependencies and exercise FastAPI endpoints in this environment.
- [ ] Run database tests against PostgreSQL.

**Validation note:** Network restrictions prevented installation from PyPI. The FastAPI test was skipped, so HTTP integration and browser rendering have not been verified here. The TMDB tests mock HTTP responses; they do not verify the real service. PostgreSQL is implemented but its adapter has not been exercised.

### Design decisions

- SQLite is the default for local learning and PostgreSQL is configurable without changing API code.
- TMDB credentials are read from the environment; no secrets belong in Git.
- Local catalog data is the basis for later recommendations; API search does not call TMDB directly.
- Phase 1 uses a deliberately small plain HTML/JS interface. React and TypeScript remain Phase 6.
- Phase 1 did not claim AI/ML capability; Phase 2 now implements and smoke-tests the content-based algorithm.

## Phase 2: Content-based recommendations

- [x] Implement sparse TF-IDF feature extraction and cosine similarity from first principles.
- [x] Weight categorical genre features 2x relative to plot-word features.
- [x] Retrieve same-source catalog rows in a single database query.
- [x] Add deterministic top-k ranking, exclusion of seed movie, and shared-feature explanations.
- [x] Add recommendations endpoint and integrate the movie-detail dialog.
- [x] Compare Precision@2, Recall@2 and MRR@2 against popularity on three fictional queries.
- [x] Pass 18 core tests (10 Phase 1 tests plus 8 Phase 2 tests), compile Python, check JavaScript syntax.
- [ ] Exercise FastAPI and browser rendering with dependencies installed.
- [ ] Import real TMDB movies and evaluate with an independent, larger labeled dataset.

The standard-library implementation makes the math transparent and avoids uninstalled ML dependencies. It refits the model on demand and scans the catalog; it is not optimized for a large production corpus. Demo accuracy is not a real-world quality estimate.

## GitHub Pages preview

- [x] Add a reproducible export containing only fictional data and precomputed Python recommendations.
- [x] Support the existing catalog UI in static mode using a local request adapter.
- [x] Pass 19 Python core tests and 4 JavaScript preview tests.
- [x] Publish Phase 2 preview via GitHub Pages and verify search/recommendations in the live browser.
- [ ] Deploy and test the complete FastAPI/TMDB service separately; Pages hosts static files only.

## Phase 3: Semantic AI search

- [x] Add pretrained sentence embedding adapter and FAISS exact vector index.
- [x] Fit separate demo/TMDB catalogs and invalidate cached indexes on metadata changes.
- [x] Add semantic search endpoint, AI search UI, and browser-side embedding implementation.
- [x] Implement repeatable semantic-versus-lexical evaluation command.
- [x] Pass 25 Python core tests and 7 JavaScript tests, including deterministic mock encoders.
- [ ] Run real Python MiniLM/FAISS inference and benchmark with optional packages installed.
- [ ] Evaluate retrieval on an independently labeled real movie corpus.

The local environment still lacks FastAPI, Sentence Transformers and FAISS. Tests verify the algorithmic plumbing with injected encoders; they do not validate trained-model accuracy. The public preview uses a quantized browser model and does not require the Python server.

## Phase 4: Personalization

- [x] Persist users, expiring/revocable sessions, ratings and watchlists with SQLite/PostgreSQL-compatible schema.
- [x] Add local account registration/login/logout, hashed passwords and session tokens, authenticated profile routes, and account-scoped preferences.
- [x] Blend positive/negative TF-IDF affinity with popularity and catalog-rating priors; exclude already rated or saved films and support cold start.
- [x] Implement watchlist/rating controls, My library, and For you; the Pages preview stores preferences only in the browser.
- [x] Export the exact Python pairwise similarity matrix and test browser/Python ranking parity.
- [x] Pass 33 Python tests and 10 JavaScript tests, including session expiry and isolation.
- [ ] Run authored HTTP integration tests with FastAPI/httpx available (three skipped).
- [ ] Verify PostgreSQL adapter, live TMDB and real-world recommendation quality.
- [ ] Before exposing accounts publicly, add rate limiting, HTTPS/proxy configuration, recovery flows, monitoring and deployment security review.

The preview is static and uses fictional data. It creates no real accounts; browser preferences are not synchronized across devices. The full-app account implementation is for local development, not a production-ready authentication system. Hybrid ranking is content-based, not collaborative filtering or learned user embeddings; its weights are heuristics.

### Next phase

Phase 5 will add retrieval-grounded recommendation explanations, referencing catalog evidence rather than inventing movie facts.
