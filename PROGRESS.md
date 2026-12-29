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
- [x] Verify live TMDB import with an actual user-provided API token (subsequently confirmed during Phase 6).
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
- [ ] Verify PostgreSQL adapter and independently labeled real-world recommendation quality (live TMDB import confirmed during Phase 6).
- [ ] Before exposing accounts publicly, add rate limiting, HTTPS/proxy configuration, recovery flows, monitoring and deployment security review.

The preview is static and uses fictional data. It creates no real accounts; browser preferences are not synchronized across devices. The full-app account implementation is for local development, not a production-ready authentication system. Hybrid ranking is content-based, not collaborative filtering or learned user embeddings; its weights are heuristics.

## Phase 5: Retrieval-grounded explanations and UI polish

- [x] Add structured pairwise evidence: shared genres, plot terms, exact synopsis excerpts with source IDs, and cosine-score decomposition.
- [x] Explain positive and negative personalized ranking signals using the same retrieved metadata; retain the Phase 4 ranking formula.
- [x] Regenerate the GitHub Pages preview locally with Python-exported evidence and browser/Python parity.
- [x] Replace numeric rating selection with interactive five-star controls, provide a decorated audience score, render similarity percentages, and adopt a dark crimson/charcoal palette.
- [x] Verify 37 passing Python tests (3 HTTP tests skipped), all 10 JavaScript tests, and JavaScript syntax.
- [x] Render the static preview in Brave and manually verify details, percentage labels, expanded evidence, rating, personalized results, library and clear-rating interaction.
- [x] Import real TMDB movies with a configured API read token (confirmed during Phase 6); independent relevance evaluation remains pending.
- [ ] Run full HTTP integration tests and real semantic inference once dependencies can be installed.
- [x] Commit the regenerated static preview to GitHub main (Phase 5–6 synchronization commit `5676a6e`; Pages deployment itself not rechecked).

Phase 5 is extractive, retrieval-grounded and deterministic; it does not use an LLM or claim generative RAG. The phase retains the intentionally fictional static dataset because no live TMDB credentials are configured. The new UI palette is a scoped polish pass; the React/TypeScript rebuild remains Phase 6.

## Phase 6: React/TypeScript frontend and TMDB integration (implementation checkpoint)

- [x] Author React/TypeScript frontend source, Vite configuration, API client, responsive cinematic theme, and typed movie/profile/evidence models.
- [x] Preserve discover/search/filter/pagination, semantic search, account/library, ratings, watchlist, personalized ranking and recommendation evidence in the new source.
- [x] Read TMDB API token from a private ignored `.env` or shell environment; never expose it to the browser. Prepare `.env` without overwriting an existing file.
- [x] Add safe TMDB backdrop URLs and an additive database migration; retain existing movie and preference data.
- [x] Add source counts and source-aware catalog queries; default to real imported films when available, with a labeled demo fallback.
- [x] Serve the built React frontend from FastAPI when available; maintain the working Phase 5 fallback otherwise.
- [x] Pass 41 core Python tests and all 10 reusable JavaScript tests. Parse the non-JSX TypeScript files with Node's TypeScript parser.
- [x] Install React/Vite/TypeScript dependencies, run full typecheck and both production/demo builds in GitHub Actions (validation run 50868776784).
- [ ] Render/validate the React frontend in a browser; local npm access was denied.
- [x] User completed live TMDB import in their downloaded project: 200 upserts, 194 unique TMDB movies verified via a read-only database query, all with poster paths. Backdrop re-import on the new schema is pending.
- [ ] Verify the full app HTTP endpoints, semantic inference, and PostgreSQL; publish a built preview separately only after validation.

**Checkpoint:** the new frontend builds in CI; no compiled artifact was installed locally or deployed. The legacy frontend and regenerated static demo remain usable. A live import succeeded in the user's separate downloaded copy. The token and database remain private, and neither is part of the repository.

## Phase 7: Backend optimization, security and reliability

- [x] Cache fitted content models by committed catalog revision and source; preserve personalized ranking isolation and invalidate on imports.
- [x] Keep separate source-specific semantic indexes and reutilize catalog snapshots; batch profile library lookups and add database indexes.
- [x] Add bounded per-peer request limits, 16 KiB streamed mutation body cap, private-route protections, frontend CSP and secure-cookie configuration.
- [x] Run read-only real-catalog performance and top-five parity diagnostic: 194 movies, 20 queries, 8.118 ms cold median vs 0.822 ms warm median, identical rankings. No relevance accuracy claim.
- [x] Add tests for cache behavior, metadata migration and security safeguards; add full HTTP integration cases.
- [x] Pass 48 runnable Python tests and 10 JavaScript adapter tests; 4 HTTP tests were authored but skipped in the standard-library environment.
- [x] Add CI validation and verify all 52 Python tests (including four HTTP integration tests), 10 JavaScript tests, TypeScript typecheck, and normal/demo Vite builds in [run 50868776784](https://github.com/Voltrezzz/Cinemind/actions/runs/50868776784). The restricted local Windows process could not create asyncio loopback sockets, so this full suite ran on GitHub's Ubuntu runner.
- [ ] Visually verify the built React UI, real embedding inference, PostgreSQL and independently labeled recommendation relevance.
- [ ] Production deployment, distributed controls, monitoring, account recovery and security review.

### Next action

## Phase 8: deployment, CI/CD and architecture

- [x] Change the public Pages publishing source from `main/docs` to GitHub Actions.
- [x] Author fixture-only test-gated React demo deployment, container build with explicit build-context allowlist, persistent volume and non-root runtime.
- [x] Add Chromium browser integration checks for the demo subpath and isolated full app, with desktop and mobile screenshots.
- [x] Document both deployment modes, architecture, local container usage, rollback and remaining production prerequisites.
- [x] Verify CI container and browser checks and successful public Pages deployment in [run 51583437992](https://github.com/Voltrezzz/Cinemind/actions/runs/51583437992): all 52 Python tests, 10 JS tests, both React builds, full container build, and demo/full Chromium smoke checks passed. The first run's startup health check failed on a connection reset; commit `b28f285` fixed the readiness retry.
- [ ] Production hosting of the real TMDB-backed app, PostgreSQL validation, actual semantic inference, independent relevance evaluation and security review remain separate work.

## Real public TMDB catalog

- [x] Add a separate real-catalog build with compact fitted vectors, browser rankings, real IDs and isolated persistent browser preferences.
- [x] Import real provider records using a private Actions secret in a temporary SQLite database; export only public metadata and normalized recommendation vectors. Schedule weekly catalog refreshes.
- [x] Verify local browser/Python recommendation parity and reject empty/fictional exports.
- [x] Verify live Actions secret, successful TMDB import (635 real movies), real-catalog browser smoke checks and Pages deployment in [run 51586067486](https://github.com/Voltrezzz/Cinemind/actions/runs/51586067486). The live website was refreshed and verified with real movie details and similarity percentages.
- The user selected GitHub Pages for now. Public cross-device accounts and a hosted SQL server are not part of this release.

## Phase 9: real-world recommendation evaluation

- [x] Add MovieLens CSV validation and input fingerprints, global temporal train/validation/test split, warm-user cohorts and full unseen-candidate ranking.
- [x] Implement popularity and signed genre-affinity baselines plus Precision@K, Recall@K, NDCG@K, MRR@K, hit rate and catalog coverage.
- [x] Add protocol unit tests and independent real-data evaluation workflow; only aggregate metrics are exported.
- [x] Add [recruiter-facing engineering inventory](FEATURES.md) and [evaluation protocol](docs/phase-9.md).
- [x] Verify real MovieLens benchmark in [run 51593266685](https://github.com/Voltrezzz/Cinemind/actions/runs/51593266685); 100,836 ratings, 9,742 movies, 610 users, 29 eligible test users. Record measured results and source fingerprints in [the versioned baseline](docs/evaluation/phase-9-baseline.json). Official download TLS verification failed; pinned license-preserving mirror succeeded without disabling TLS.
- [ ] Before learning-to-rank tuning, increase pre-test evaluation coverage via rolling chronological validation; retain the fixed held-out final test.
- Next: collaborative filtering, then matrix factorization, hybrid ranking and learning to rank using the same evaluation protocol.

## Phase 10: collaborative filtering

- [x] Build sparse item-item co-like associations with normalized cosine, minimum support and shrinkage; use bounded cache and top-K heap for signed preference inference.
- [x] Add real MovieLens collaborative ranker to the same chronological evaluation protocol, with pinned data snapshot and no future labels.
- [x] Attach aggregate item relationships to real TMDB catalog through unambiguous ID mapping; publish no raw interactions, distribute dataset license and attribution.
- [x] Add audience recommendations to the real catalog dialog, without mixing them into the metadata ranker or substituting fake relationships.
- [x] Add backend, browser adapter and real catalog smoke tests plus technical feature documentation.
- [x] Verify real benchmark in [run 51594828149](https://github.com/Voltrezzz/Cinemind/actions/runs/51594828149): identical Phase 9 dataset checksums, NDCG@10 0.1321 versus 0.1007 popularity (31.2% relative improvement; 29 eligible test users). [Aggregate report](docs/evaluation/phase-10-collaborative.json).
- [x] Verify public catalog deployment in [run 51594828027](https://github.com/Voltrezzz/Cinemind/actions/runs/51594828027): 66 Python tests, 11 JavaScript tests, builds and browser smoke passed; 635 TMDB movies, 226 mapped and 190 with supported associations.
- Next: matrix factorization.

## Phase 11: matrix factorization

- [x] Implement explicit-rating biased matrix factorization from scratch with seeded SGD, regularization, compact factors and training diagnostics.
- [x] Evaluate trained historical factors and new-viewer fold-in against the same chronological baselines; fix parameters up front.
- [x] Export supported, unambiguous TMDB item factors only, with licensed dataset provenance; no historical user factors or raw ratings.
- [x] Add local browser ridge-regression profile inference using Cholesky and a learned audience taste ranking option; preserve existing content ranking and cold-profile message.
- [x] Add unit, Python/JavaScript numerical parity and real-catalog browser validation, plus recruiter-facing technical documentation.
- [x] Verify independent benchmark in [run 51596464568](https://github.com/Voltrezzz/Cinemind/actions/runs/51596464568); fixed test NDCG@10 matrix factors 0.0183, fold-in 0.0862, collaborative 0.1321. Training RMSE 1.0316 → 0.7491; no ranking improvement claimed. [Aggregate report](docs/evaluation/phase-11-matrix.json).
- [x] Verify real catalog build and browser checks in [run 51596464554](https://github.com/Voltrezzz/Cinemind/actions/runs/51596464554): 633 real TMDB movies, 198 covered by 16-dimensional item factors, 100,836 training ratings, 70 Python and 12 JS tests passed. On-device fold-in verified.
- Next: multi-signal hybrid ranking.

## Phase 12: validation-calibrated hybrid ranking

- [x] Implement four-signal availability-aware score fusion, signed and tie-aware rank normalization, neutral missing evidence and popularity cold start.
- [x] Implement three rolling pre-test validation windows and seven fixed weight trials using query-weighted NDCG, then evaluate frozen weights on the original final test.
- [x] Export up to 64 high-support co-like edges per mapped movie and selected aggregate calibration metadata; fit production item parameters separately.
- [x] Make hybrid the default public For you mode with signal explanations and content/latent alternatives; browser preferences remain local.
- [x] Add Python/JavaScript fusion parity, synthetic recommendation tests, temporal calibration tests and real-catalog browser smoke; document proxy differences and limitations.
- [x] Verify real benchmark in [run 51603542104](https://github.com/Voltrezzz/Cinemind/actions/runs/51603542104): 58 pre-test user-window queries in three windows selected 0.10 content, 0.75 collaborative, 0.05 matrix, 0.10 popularity; final test NDCG@10 0.1366 versus 0.1321 collaborative and 0.1007 popularity (29-user cohort). [Versioned report](docs/evaluation/phase-12-hybrid.json).
- [x] Verify real catalog in [run 51603541912](https://github.com/Voltrezzz/Cinemind/actions/runs/51603541912): independent pre-test calibration produced the same weights; 634 TMDB movies, 190 supported co-like and 198 supported latent factors, 74 Python and 14 JS tests plus real browser checks passed.
- Next: learning to rank.

## Phase 13: supervised pairwise learning to rank

- [x] Fit a six-feature linear ranking head from bounded, deterministic preference contrasts in rolling pre-test windows using query-balanced regularized logistic loss.
- [x] Freeze coefficients before final test; compare on the same complete candidate cohort, without reporting training-window scores as independent learned-model validation.
- [x] Export only aggregate coefficients/diagnostics and serve browser-local experimental inference alongside the default hybrid, with popularity cold start, recommendation reasons and seen-title exclusion.
- [x] Add numerical parity, leakage-invariance, learning objective and browser tests; write [technical guide](docs/phase-13.md).
- [x] Record failed v1 benchmark ([run 51606500585](https://github.com/Voltrezzz/Cinemind/actions/runs/51606500585), [report](docs/evaluation/phase-13-ltr-v1.json)): objective reduced but NDCG@10 0.0000. The v1 test/release workflow passed implementation smoke checks, not ranking quality. Default hybrid unchanged.
- [x] Revise contrast sampling to uniform, constrain signal coefficients to nonnegative, add independent earlier-to-last pre-test diagnostic; preserve v1 and mark test reuse exploratory.
- [x] Verify v2 pinned MovieLens benchmark in [run 51607389210](https://github.com/Voltrezzz/Cinemind/actions/runs/51607389210): 31,904 pairs / 58 pre-test queries; test NDCG@10 0.1573 vs 0.1366 hybrid, while recall decreased slightly. Earlier-window diagnostic NDCG@10 0.1240 vs 0.0839 popularity (14 queries). [Aggregate report](docs/evaluation/phase-13-ltr-v2.json). Reused test is exploratory, not blind validation.
- [x] Verify v2 live catalog deployment in [run 51607389150](https://github.com/Voltrezzz/Cinemind/actions/runs/51607389150): independent pre-test fit reproduced all six coefficients; 634 real TMDB films; 80 Python, 16 JS and real Chromium checks passed; Pages deployment succeeded.
- Machine learning roadmap complete. Next: B1 hybrid lexical + dense retrieval (Search and AI).

## Phases 14–18: Search and AI

- [x] Phase 14: BM25 inverted postings plus MiniLM reciprocal rank fusion, explicit lexical fallback and offline mode. [Guide](docs/phase-14.md).
- [x] Phase 15: evidence-backed two-hop movie/genre/synopsis-term graph and clickable film connections. [Guide](docs/phase-15.md).
- [x] Phase 16: bounded conversational retrieval with context, more results, grounded why answers, title-based graph discovery and reset. [Guide](docs/phase-16.md).
- [x] Phase 17: rule-based structured constraints, strict eligibility before rank fusion, refinement and contradiction clarification. [Guide](docs/phase-17.md).
- [x] Phase 18: catalog-vocabulary OSA edit-distance spelling suggestions, conservative abstention, explicit confirmation. [Guide](docs/phase-18.md).
- [x] Local 26 JavaScript tests passed (10 new) and Python smoke script syntax verified; fixture-based model tests do not demonstrate live embedding quality.
- [x] First browser CI run [51731162960](https://github.com/Voltrezzz/Cinemind/actions/runs/51731162960) blocked deployment because a test selector ambiguously matched the navigation and form buttons; scoped the locator to the form and reran CI.
- [x] Verify complete CI in [run 51731428847](https://github.com/Voltrezzz/Cinemind/actions/runs/51731428847): 637 real TMDB films, 80 Python and 26 JS tests, demo/full/real Chromium flows, frontend/container builds and Pages deployment passed. Actual catalog diagnostic: 634/634 distinct title top-1, 113/120 generated typo corrections, 7 abstentions, 0 incorrect suggestions, 5,465 verified graph paths. [Report](docs/evaluation/phase-18-search-diagnostics.json). No human relevance or real dense download benchmark claimed.
- Search and AI roadmap complete. Next: C1 incremental ingestion, followed by approved backend/DSA/engineering stages.

## Phase 19: incremental TMDB ingestion

- [x] Implement versioned per-feed checkpoints, generation cohort membership, bounded page budgets, atomic compare-and-commit against stale workers and delta-only metadata writes/revision changes.
- [x] Add transient network/HTTP retries, Retry-After, validation and safe failure messages; retain old local records and preferences.
- [x] Add `sync-tmdb` and public-only SQLite checkpoint export, cache restore/save, deliberate process restart and actual cohort replay verification in CI.
- [x] Pass eight new ingestion/retry tests plus 16 existing catalog, TMDB and cache tests; document [architecture and limits](docs/phase-19.md).
- [x] Verify real TMDB restart/replay and full release in [run 51742198742](https://github.com/Voltrezzz/Cinemind/actions/runs/51742198742): 35 pages, resumed at page 4, 700 received / 636 exported, 636 unchanged on exact replay and unchanged revision, 88 Python + 26 JS tests and Chromium passed, Pages deploy/cache save succeeded. [Aggregate report](docs/evaluation/phase-19-ingestion.json).
- [x] Verify cross-release checkpoint restoration in [run 51788717517](https://github.com/Voltrezzz/Cinemind/actions/runs/51788717517): restored original cache; generation 2, 35 pages, 700 received (6 inserted / 163 updated / 531 unchanged); exact replay 638 unchanged, revision 64 preserved; cache saved and Pages deployed. [Evidence](docs/evaluation/phases-20-24-release.json). Earlier follow-up run 51742846980 was cancelled before ingestion.

## Phases 20–24: backend and DSA

- [x] C2 enriched provider metadata, refresh budgets/staleness reporting, real cast and director graph edges, lexical indexing and movie details. [Guide](docs/phase-20.md).
- [x] C3/D7 public revision-aware LRU/TTL response cache, invalidation and coalescing. [Guide](docs/phase-21.md).
- [x] C4 keyset feed with revision-bound cursors, SQLite index plan and disposable PostgreSQL service integration. [Guide](docs/phase-22.md).
- [x] C7 exact-vs-LSH benchmark with artifact output; leave exact retrieval in production. [Guide](docs/phase-23.md).
- [x] D6 local movie-night group aggregation, per-viewer similarities and group interface. [Guide](docs/phase-24.md).
- [x] Local test run: 92 Python passed of 97 discovered (5 skipped due to test dependencies/service), 28 JavaScript passed. Local TypeScript build unavailable because frontend dependencies are not installed.
- [x] First integrated CI [51788571176](https://github.com/Voltrezzz/Cinemind/actions/runs/51788571176): 96 Python passed (one PostgreSQL test executed successfully in its separate integration job), 28 JS passed; release stopped at TypeScript TS7022 for cursor-page inference. Added an explicit page type and retriggered validation.
- [x] [Corrected integrated CI run 51788717517](https://github.com/Voltrezzz/Cinemind/actions/runs/51788717517): 638/638 enriched movies, zero failed details, 97 distinct Python and 28 JS tests passed across jobs, PostgreSQL 16, all frontend/container builds, Chromium and Pages deployment succeeded. ANN multiprobe recall@10 34.3% on 100 queries; p50 0.458 ms vs 1.522 ms exact, not promoted to production. [Release evidence](docs/evaluation/phases-20-24-release.json).
- Next: E1 load testing, E5 dataset/model evidence, E2 decision records, E3 migrations and E4 security checks.

## Phases 25–29: release engineering and security

- [x] E1 isolated bounded HTTP load harness, mixed workload, status/shape validation, per-route latency and CI report. [Guide](docs/phase-25.md).
- [x] E5 versioned unsigned manifest binding actual input hashes, model sections, license and exact catalog bytes. [Guide](docs/phase-26.md).
- [x] E2 architecture decisions and diagram with alternatives and trade-offs. [ADRs](docs/architecture-decisions.md).
- [x] E3 transactional schema migrations, SQLite and PostgreSQL startup serialization, ledger, legacy adoption and rollback. [Guide](docs/phase-28.md).
- [x] E4 request security hardening, public Pages and SQLite checkpoint privacy gates. [Guide](docs/phase-29.md).
- [x] Local validation: 107 Python tests discovered (101 passed, six dependency/service-gated skips), 28 JavaScript tests passed. HTTP listener benchmark and real artifact security checks run on CI; local tests validate harness and guard logic without external data or sockets.
- [x] Initial release [51792252868](https://github.com/Voltrezzz/Cinemind/actions/runs/51792252868): 150/150 HTTP requests, manifest, privacy gate, warm migration, all application checks and PostgreSQL passed. Corrected the load report's small-sample p95 convention to nearest-rank and added a regression test; remeasure on a new release.
- [x] Initial full release verified: [51792252868](https://github.com/Voltrezzz/Cinemind/actions/runs/51792252868), 107 distinct Python plus 28 JS tests, PostgreSQL migration ledger and seek traversal, frontend/container builds, all Chromium tests, 638 real movies, 150/150 HTTP requests, manifest and release guard, warm checkpoint migrated and saved, Pages deployed. [Machine-readable evidence](docs/evaluation/phases-25-29-initial-release.json).
- [ ] Final corrected nearest-rank load measurements from [run 51792701646](https://github.com/Voltrezzz/Cinemind/actions/runs/51792701646) (rerun in progress; prior release fully deployed). Corrected percentile regression test passed locally.
- Requested engineering roadmap complete. The remaining C10 hosted backend requires a separately approved hosting solution; any further engineering work should be guided by observed bottlenecks and user needs.

## Phase 30 — AI search responsiveness and social film diary

- [x] Offload semantic inference to a Web Worker; soft fallback, hard watchdog and abort tests.
- [x] Half-star ratings and watched-only records, separate Watched view, persistent account migration.
- [x] Mutual friend requests, private friend activity, explicit suggestions and anonymous community aggregates.
- [x] Add focused worker, storage, migration, API and browser smoke tests.
- [ ] Verify full CI builds/browser/PostgreSQL and deployment; public shared accounts require approved persistent hosting.

- [x] First run 51802811862 passed Python/API/JS, TypeScript, Docker, PostgreSQL and demo/full Chromium; the real-catalog smoke test revealed a legacy whole-star accessibility label changed. Restored full-star labels while keeping half-star targets.
- [x] Prepare optional hosted Docker/Render web service with external persistent PostgreSQL. Verify public Pages data and hashes on startup, import public metadata without touching accounts; serve validated model assets for authenticated browser ranking. Added real-snapshot replay/private-data checks and two-account hosted browser test.
- [ ] Corrected integrated release and optional live hosted provisioning (external database connection required).

## Phase 31 - Featured carousel and Discover navigation

- [x] Replace the fixed movie banner with a catalog-backed slideshow and accessible manual controls.
- [x] Consolidate semantic search within Discover; keep account and recommendation pages focused on their own content.
- [x] Extend fixture and real-catalog Chromium smoke coverage.

## Phase 32 — Real Supabase accounts on Pages

- [x] SDK adapter, email/password login and signup, guest rating gate, session-aware cloud preferences, friend activity and suggestions.
- [x] PostgreSQL migration with normalized tables, RLS, restricted RPC authorization and half-star aggregates.
- [x] Public configuration publishing guard and PostgreSQL/SDK browser test coverage.
- [x] Provision dedicated free Supabase project in Mumbai, run migration, configure Pages redirect and email confirmation, and connect the public project configuration.
- [x] Live PostgreSQL verification: four private tables, RLS enabled on all, no direct private schema access for anonymous or authenticated browser roles, public aggregate allowed, anonymous preference writes denied, authenticated preference RPC granted, initial community rating count zero.
- [x] Configure domain-free custom SMTP: Brevo verified sender, dedicated active standard SMTP credential, port 587, Cinemind sender name, Supabase encrypted credential storage. No paid service or domain purchased. First delivery remains unverified.
- [ ] Verify live signups, ratings and friend interactions against the provisioned service.

## Phase 33 - Polished profile, guest-first ratings, friend ratings and reviews

- [x] Profile avatar and film diary with counts, rating histogram, library tabs and review date; richer Discover filters and auth panel; remove redundant real-catalog notice.
- [x] Guest draft isolation and transactional conflict-preserving Supabase import, precise rating modification dates and movie-specific accepted-friend ratings.
- [x] Bounded TMDB review excerpts added to trusted detail refresh with original review link; no private keys or full reviews published.
- [x] Local Python tests: 118 discovered, 110 passed, eight service/dependency-gated skips; 32 JavaScript tests passed. Live migration verified: rating timestamp exists, both new RPCs reject anonymous execution and permit authenticated execution. First run 51977065270 stopped at an ambiguous heading locator; corrected and validated in [run 51977776736](https://github.com/Voltrezzz/Cinemind/actions/runs/51977776736): TypeScript, PostgreSQL, demo/full and real-catalog Chromium, TMDB enrichment, release guard and Pages deployment all successful.
- [x] Live site smoke: 585 real movies, redesigned filters, no redundant TMDB banner, 4.5-star guest draft without community mutation, three Interstellar TMDB review previews, no friend section for a guest, and enabled account sign-in.
- [x] Brevo account verified and custom SMTP saved in Supabase. Dedicated key expires 2027-12-26 or after 90 days of inactivity; rotate before expiry. Only encrypted server-side configuration contains the key.
- [ ] Owner will test verified signup later; first transactional email, real authentication, multi-account ratings and friendship flows still need end-to-end confirmation.

## Phase 34 - Where to watch, trailer previews and personalized Discover

- TMDB detail ingestion selects a YouTube trailer, preferring official uploads. JustWatch availability via TMDB is grouped by subscription, free, ads, rental and purchase for India (default), US, UK, Canada, Australia, Singapore and UAE. The date is the snapshot time. Links open TMDB for current options. Details become eligible for refresh after seven days.
- The hero and movie dialog use a single visible YouTube player with native sound controls. Autoplay starts muted when network estimates indicate 4G, at least 5 Mbps and at most 200 ms RTT. Reduced motion, data saving, missing estimates and a remembered static-image preference suppress autoplay. Missing trailers keep the artwork. Failed embeds retain a YouTube link.
- After a rating, Discover reuses the hybrid ranker to blend content, audience overlap, latent factors and popularity across available signals. It excludes library entries, separates draft and member inputs, and shows up to eight picks on the unfiltered first page. Three stars is neutral for content matching.
- Search includes editable prompts and a choice of hybrid or keyword retrieval. The account panel, filters and slideshow controls share the red and white theme.
