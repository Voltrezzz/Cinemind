# Cinemind — engineering features

Cinemind is a real TMDB-backed discovery site and a software engineering portfolio project. This document describes the implementation behind the interface, separates verified functionality from planned work, and supplies reproducible evidence. It is maintained with each implementation commit.

## Implemented foundations

| Capability | Implementation | Verification |
| --- | --- | --- |
| Real movie catalog | TMDB API → temporary SQLite → metadata and sparse vectors → static artifact on Pages; token is confined to GitHub Actions. | [Real catalog release](https://github.com/Voltrezzz/Cinemind/actions/runs/51586067486): 635 records at release time. |
| Content recommendation | Sparse TF-IDF with genre features, cosine ranking, and feature-overlap evidence. | Python/JavaScript ranking parity and browser integration tests. |
| Semantic search | Optional Sentence Transformer/FAISS backend and quantized browser encoder. | Adapter tests; independent real-model retrieval quality is not yet established. |
| Personalization | Signed content preferences and popularity priors, five-star feedback and watchlist. | User isolation in local API tests; browser-local preferences on Pages. This is not collaborative filtering yet. |
| Application architecture | React/TypeScript frontend, FastAPI, relational SQLite/PostgreSQL adapter, cached model fitting, Docker. | CI typecheck, builds, HTTP and browser checks; PostgreSQL production deployment remains pending. |
| Release automation | Test-gated GitHub Pages build and weekly TMDB refresh. | [Successful deployment](https://github.com/Voltrezzz/Cinemind/actions/runs/51586067486). |

## Phase 9 — historical recommendation evaluation (A3)

**Problem:** The existing fictional smoke benchmark verifies implementation behavior but cannot substantiate recommendation quality on human preferences.

**Implementation:** `cinemind/ranking_evaluation.py` loads official MovieLens development CSVs, validates IDs and rating data, fingerprints the input files and constructs chronological training, validation and test folds. Popularity and signed genre-affinity baselines rank the entire eligible training catalog, excluding items a user has already rated. Ranking is evaluated with Precision@K, Recall@K, NDCG@K, MRR@K, hit rate and catalog coverage. Cohort and excluded-positive counts are reported so coverage restrictions remain visible. Future ratings are never passed to rankers; validation is the tuning fold and test is reserved for final comparison. A separate GitHub Actions job downloads data from GroupLens and publishes only aggregate metrics.

See [protocol, commands, and limitations](docs/phase-9.md) and the [versioned baseline report](docs/evaluation/phase-9-baseline.json). The [successful benchmark](https://github.com/Voltrezzz/Cinemind/actions/runs/51593266685) processed 100,836 historical ratings on 9,742 movies (610 users). The strict final test cohort contained 29 warm users and 8,187 candidate movies. Popularity achieved NDCG@10 of 0.1007; genre affinity achieved 0.0213. This is a small-cohort offline baseline, **not** a production accuracy claim or evidence of improvement.

## Phase 10 — item-item collaborative filtering (A2)

Compute shrinkage-regularized cosine similarity of positive audience interaction sets, using a sparse user/item posting index, minimum shared-user support, a bounded association cache and a top-K heap for signed personal preference ranking. Fit only on historical folds for offline evaluation. For the public site, train separately on the pinned MovieLens snapshot, map unambiguous movie IDs to TMDB and publish only supported aggregate item associations. The **Often liked together** section does not substitute fictional results for unmatched movies. Source attribution and the MovieLens data license accompany the transformed data.

**Verified result:** test NDCG@10 increased from 0.1007 (popularity) to 0.1321 (item collaborative), a 31.2% relative improvement on a 29-user warm offline test cohort with 8,187 candidate movies. The [verified production release](https://github.com/Voltrezzz/Cinemind/actions/runs/51594828027) supported 190 of 226 mapped TMDB movies (635 total), and passed 66 Python and 11 JavaScript tests plus real-catalog Chromium coverage. See [implementation guide](docs/phase-10.md) and [versioned evaluation report](docs/evaluation/phase-10-collaborative.json). This is an exploratory benchmark, not proof of production-wide relevance improvement.

## Phase 11 — matrix factorization (A4)

Implement biased explicit-rating factorization from scratch using deterministic stochastic gradient descent on sparse observed ratings, L2 regularization, 16-dimensional latent factors and separate user/item bias terms. Evaluate both trained user factors and ridge-regression fold-in on fixed chronological splits. Publish only supported, unambiguous TMDB-mapped item factors and their biases, not individual user data. The browser learns a preference vector locally by solving regularized normal equations through Cholesky decomposition, then ranks unseen supported movies in **For you → Learned audience taste**.

**Verified result:** on the identical 29-user test cohort, NDCG@10 was 0.0183 for trained user factors and 0.0862 for fold-in, both below collaborative filtering's 0.1321. Training RMSE dropped from 1.0316 to 0.7491, but that is not a ranking improvement. The [tested release](https://github.com/Voltrezzz/Cinemind/actions/runs/51596464554) trained on 100,836 historical ratings and exported factors for 198 of 633 real TMDB movies. All 70 Python and 12 JavaScript tests and actual Chromium flows passed. See [technical guide](docs/phase-11.md) and [versioned report](docs/evaluation/phase-11-matrix.json). The experimental ranker is opt-in; its limitations are preserved rather than claiming superiority.

## Phase 12 — validation-calibrated hybrid ranking (A1)

Fuse four bounded, normalized signals (content similarity, co-like relationships, latent factor predictions, and popularity). Three rolling chronological pre-test windows select among seven predeclared positive weight vectors using NDCG@10; final test labels cannot enter calibration. Availability-aware normalization preserves partially mapped catalog titles, cold start defaults to popularity, and seen titles are excluded. The Python benchmark and browser share fusion semantics; publicly the default **For you → Hybrid recommendations** mode uses real TMDB content and exported MovieLens model artifacts without uploading personal data.

**Verified result:** 58 pre-test user-window queries selected 10% content, 75% collaborative, 5% latent and 10% popularity weights; the frozen hybrid achieved test NDCG@10 of 0.1366 versus 0.1321 collaborative and 0.1007 popularity (3.4% and 35.7% relative improvements respectively on the 29-user test cohort). The [release workflow](https://github.com/Voltrezzz/Cinemind/actions/runs/51603541912) independently selected the same weights, processed 634 real TMDB movies, and passed 74 Python, 14 JavaScript and Chromium integration tests. These are offline proxy metrics, not evidence of production-wide relevance or statistical significance. See [engineering guide](docs/phase-12.md) and [aggregate report](docs/evaluation/phase-12-hybrid.json).

## Phase 13 - supervised pairwise learning to rank (A5)

Train a linear RankNet-style ranking head on earlier time-window feature tables, using query-balanced logistic preference loss, deterministic uniform contrast sampling, L2 regularization and stable projected gradient descent with monotone affinity coefficients. The six feature columns combine the four hybrid signals with explicit audience/latent evidence indicators. A separate earlier-window diagnostic tests on the last pre-test window; frozen final parameters are scored on the same full candidate universe as Phase 12. Only aggregate, versioned coefficients and training diagnostics are shipped. The public browser offers an opt-in **Learning to rank (experimental)** mode with local inference, cold-start fallback, unseen-item filtering and transparent positive model terms. [Implementation and evaluation protocol](docs/phase-13.md).

**Verified exploratory result:** the original unconstrained hard-sampling v1 failed (NDCG@10 0.0000; [report](docs/evaluation/phase-13-ltr-v1.json)). Revised v2 trained on 31,904 pairs across 58 pre-test user-window queries. The [v2 benchmark](https://github.com/Voltrezzz/Cinemind/actions/runs/51607389210) measured NDCG@10 0.1573 versus fixed hybrid 0.1366 and popularity 0.1007 (15.2% and 56.3% relative gains on the same 29-user exploratory test cohort). Precision improved, recall declined slightly, hit rate unchanged. The independently trained earlier-window head achieved 0.1240 versus 0.0839 popularity on 14 pre-test queries. V1 failure informed v2 design, so the reused final test is not a new blind external study. See [versioned v2 report](docs/evaluation/phase-13-ltr-v2.json). Retain hybrid as default; no production-wide quality claim.

The [verified v2 release](https://github.com/Voltrezzz/Cinemind/actions/runs/51607389150) reproduced the coefficients independently, processed 634 real TMDB films and passed 80 Python, 16 JavaScript and Chromium integration tests before publishing to Pages.

## Phases 14–18 — Search and AI engineering (B1–B5)

| Stage | Implementation and evidence |
| --- | --- |
| [14 — Hybrid retrieval](docs/phase-14.md) | BM25 inverted postings, exact title priority, MiniLM dense retrieval and reciprocal rank fusion; explicit lexical-only mode/failure fallback. |
| [15 — Knowledge graph](docs/phase-15.md) | Typed movie/genre/plot-term bipartite adjacency maps; weighted two-hop traversal with literal shared-entity paths and browser caching. |
| [16 — Grounded conversational discovery](docs/phase-16.md) | Bounded retrieval dialogue state supporting more results, why a result was retrieved, exact-title graph exploration and reset; literal synopsis evidence, not unrestricted generated answers. |
| [17 — Constraint extraction](docs/phase-17.md) | Explicit natural-language grammar for release year, minimum rating and genre constraints; strict pre-fusion filtering, follow-up constraint intersections, clarification on contradictions/missing metadata. |
| [18 — Spell suggestions](docs/phase-18.md) | Catalog-derived dictionary, length buckets, bounded optimal string alignment distance, ambiguity abstention and user-confirmed search suggestions. |

All five run against the real TMDB Pages snapshot without a new API key. The full local UI uses the same browser algorithms on a bounded metadata snapshot; the older standalone Python semantic endpoint remains available. Dense retrieval requires model/CDN access; embedded search diagnostics use explicit fixture encoders rather than claim real dense-model quality. The graph does not invent unavailable cast/director edges, and the dialogue does not use an LLM.

**Verified release:** [CI and deployed artifact](https://github.com/Voltrezzz/Cinemind/actions/runs/51731428847), 637 real TMDB movies, 80 Python + 26 JavaScript tests, three Chromium environments (demo, full app, real catalog) and Pages deployment passed. The [versioned catalog diagnostic](docs/evaluation/phase-18-search-diagnostics.json) found 634/634 distinct normalized titles at rank 1; for 120 generated transposition typos, 113 correct suggestions, 7 abstentions and 0 incorrect suggestions; 5,465 returned graph paths verified against actual metadata. This is a catalog-derived diagnostic, not a human-rated search relevance or independent natural-typo benchmark; dense inference/download reliability was not measured end-to-end in this release.

## Phase 19 — Incremental TMDB ingestion (C1)

Persist per-feed scan generations, page checkpoints and cohort membership using a canonical feed fingerprint. Fetch outside the database lock, validate provider response, batch-read existing records, deduplicate IDs, and commit delta writes, membership, cursor and cache revision atomically. Stale concurrent workers cannot overwrite a newer checkpoint; identical metadata skips writes and leaves the fitted-model cache intact. Bounded retries include backoff, jitter, `Retry-After` and sanitized errors. The public workflow uses a dedicated metadata-only SQLite checkpoint cache, deliberately resumes across processes and publishes only a complete current cohort. Local `sync-tmdb` preserves prior records and accounts. [Technical guide](docs/phase-19.md). This is incremental persistence and resumable discovery, not global TMDB CDC; provider pages are still fetched on a new scan.

**Verified initial and warm real releases:** [CI run 51742198742](https://github.com/Voltrezzz/Cinemind/actions/runs/51742198742) resumed from page 4 after a process restart, processed 700 records over 35 pages, exported 636 real TMDB movies, and verified 636/636 unchanged on exact replay with zero writes and no catalog revision change. [Initial report](docs/evaluation/phase-19-ingestion.json). [Warm release 51788717517](https://github.com/Voltrezzz/Cinemind/actions/runs/51788717517) restored that checkpoint, completed generation 2 and processed 700 records (6 inserts, 163 updates, 531 unchanged); exact replay of all 638 movies caused zero mutations and preserved revision 64. [Warm aggregate report](docs/evaluation/phases-20-24-release.json). Cache restoration is best-effort; each generation still fetches all configured discovery pages.

## Phases 20–24 — Backend, DSA and measured engineering

| Stage | Implemented mechanism |
| --- | --- |
| [20 – Enriched TMDB details](docs/phase-20.md) | Budgeted, TTL-based cached detail retrieval, allowlisted cast/director/keyword entities, ID-grounded graph and lexical metadata. |
| [21 – Layered caching](docs/phase-21.md) | Public response LRU/TTL plus fitted-model cache; revision invalidation, concurrent-miss protection and private-data exclusion. |
| [22 – Database seek pagination](docs/phase-22.md) | Revision-bound keyset cursor, consistent read snapshot, composite-index query plan and PostgreSQL integration job. |
| [23 – ANN benchmark](docs/phase-23.md) | Deterministic sparse hyperplane LSH, multiprobe bucket retrieval, exact top-k recall, latency and candidate fraction; experimental only. |
| [24 – Group ranking](docs/phase-24.md) | Per-viewer rank utilities, mean/least-misery compromise, seed exclusion and browser-local movie-night UI. |

**Verified real release:** [CI run 51788717517](https://github.com/Voltrezzz/Cinemind/actions/runs/51788717517): 638/638 real TMDB movies with allowlisted detail records, zero failed detail requests, 635/635 distinct normalized titles ranked first, 5,573 verified graph paths, 97 distinct Python tests passed across main and PostgreSQL integration jobs, 28 JS tests, TypeScript, Docker, Chromium and Pages deployment all passed. [Release/ANN report](docs/evaluation/phases-20-24-release.json). On 100 actual content queries, one-bit LSH multiprobe used 20.6% of candidates and obtained 34.3% exact-neighbor recall@10; p50 0.458 ms versus 1.522 ms exact on that CI runner. Because recall was low, exact ranking remains the default. This is algorithm agreement, not user relevance or a production latency SLA. The movie-night panel passed the static real-catalog mobile/browser smoke.

## Phases 25–29 — Release engineering and security

| Stage | Mechanism |
| --- | --- |
| [25 – HTTP load test](docs/phase-25.md) | 150 bounded loopback HTTP requests across three concurrency stages, real catalog, per-route latency/throughput/status, CI gate and artifact. |
| [26 – Release provenance](docs/phase-26.md) | Independent pinned dataset/ license hashes, exact catalog bytes and canonical model hashes, versioned unsigned release manifest. |
| [27 – ADRs](docs/architecture-decisions.md) | Four accepted architecture decisions with alternatives, constraints, evidence, revisit triggers and data-flow diagram. |
| [28 – Schema migrations](docs/phase-28.md) | Transactional version/checksum ledger, concurrent startup serialization, non-destructive legacy adoption, SQLite/PostgreSQL tests. |
| [29 – Security](docs/phase-29.md) | Origin/Fetch Metadata and length guards, strict Pages file and data allowlists, exact-secret scan and read-only public checkpoint inspection. |

**Verified release:** [CI run 51792252868](https://github.com/Voltrezzz/Cinemind/actions/runs/51792252868) deployed 638 real movies; 107 distinct Python and 28 JavaScript tests, PostgreSQL 16, all builds, Chromium, provenance and privacy gates passed. The isolated HTTP test succeeded on 150/150 requests; at concurrency four it measured 330.83 requests/s and 10.591 ms median latency on the CI runner. The warm checkpoint migrated and reused all 638 fresh detail records without detail requests, with 680/700 discovery records unchanged. The privacy guard verified six public files (2,648,585 bytes), exact token absence and seven catalog-only SQLite tables. [Initial measured report](docs/evaluation/phases-25-29-initial-release.json). Small-sample p95 was subsequently corrected to nearest-rank and [remeasurement](https://github.com/Voltrezzz/Cinemind/actions/runs/51792701646) was triggered; initial p95 values are superseded, not used for claims. No production throughput or comprehensive security certification is claimed.

## Approved implementation roadmap

The next commits prioritize actual engineering over UI decorations. Planned items below are **not yet implemented**, even if an earlier basic version exists.

| Area | Selected work |
| --- | --- |
| Machine learning | A3 evaluation framework, A2 collaborative filtering, A4 matrix factorization, A1 hybrid ranking and A5 pairwise learning to rank (implemented, offline evaluated and public deployment verified). |
| Search and AI | B1 hybrid lexical/dense search; B2 knowledge graph; B3 grounded conversational discovery; B4 constraint extraction; B5 spell correction (implemented, tested and deployed; catalog/fixture diagnostics documented). |
| Backend | C1 incremental ingestion, C2 enriched catalog, C3 layered caching, C4 revision-bound keyset pagination, C7 ANN benchmark (implemented, tested, release verified; ANN experimental); C10 production backend when hosting is approved. |
| DSA | D1 top-k heap (ANN evaluation top-k); D2 inverted index (Phase 14); D3 graph traversal (Phase 15); D6 group rank aggregation (Phase 24); D7 LRU caching (Phase 21). |
| Engineering | E1 bounded HTTP load tests; E5 dataset/model release provenance; E2 ADRs; E3 migrations; E4 security controls and automated release gates (implemented, initial integrated release verified). |

## Recruiter verification

Start with the [live site](https://voltrezzz.github.io/Cinemind/), then inspect the source, [CI runs](https://github.com/Voltrezzz/Cinemind/actions), [development checkpoints](PROGRESS.md), and linked technical guides. Pages hosts the real public TMDB snapshot; a separate provisioned Supabase PostgreSQL service handles persistent cross-device accounts. The optional Python service remains separately deployable. Public verified signup requires custom SMTP.

## Phase 30 — Responsive AI search and social film diary

Dedicated semantic model worker with bounded fallback and cancellation; half-star preferences and independent watched tracking. Full-stack accounts add consent-based friend requests, private viewing activity and explicit suggestions, plus anonymous community rating histograms. Migration and tests retain old account and static preferences. [Implementation and deployment scope](docs/phase-30-social-and-search.md).

## Phase 31 - Rotating featured films and unified Discover

The featured carousel selects up to six distinct popular catalog movies, prioritizing backdrop availability. It starts on a random film, rotates every 6.5 seconds, and supports direct selection, previous/next, and play/pause. Rotation pauses during interaction, while a movie dialog is open, or while the tab is hidden; reduced-motion preferences disable autoplay by default. React clears the timer and event listeners on unmount.

Discover owns both catalog filtering and semantic search as internal modes. AI search no longer occupies a separate navigation destination; search results stay within Discover, and unrelated account pages no longer render search controls. Browser checks cover automatic rotation, manual control, movie dialog navigation, and the Discover search flow.

## Phase 32 — Supabase authentication and shared PostgreSQL film diary

Guest-first browsing with verified email/password accounts, durable half-star ratings, watched tracking, watchlists, private recommendations and consent-based friends. PostgreSQL enforces account ownership and friendship authorization through role-restricted RPCs over a private RLS schema; community ratings expose only aggregates. The TMDB catalog stays on GitHub Pages. The public Supabase project is connected and custom Brevo SMTP is configured without a domain; real signup delivery and live multi-account verification remain pending. [Architecture, setup and tests](docs/phase-32-supabase.md).

## Phase 33 - Film diary, guest drafts and social review context

An account profile includes an initial-based avatar, film totals, personal rating histogram, dated ratings and searchable-by-sort library tabs for all/rated/watched/watchlisted films. Guests can choose half-star ratings before signing in, with private tab-scoped drafts that are transferred on explicit authentication using a bounded transactional RPC; existing ratings and watchlist/watched flags are preserved. A movie-specific accepted-friend rating RPC avoids the social feed's 100-event limit. TMDB review previews are fetched only by trusted catalog ingestion, bounded to three text excerpts and linked to the original review page. Redesigned Discover filters and account panel remain responsive and keyboard-accessible. [Implementation and verification](docs/phase-33-film-diary.md).

## Phase 34 - Where to watch, trailer previews and personalized Discover

- TMDB detail ingestion selects a YouTube trailer, preferring official uploads. JustWatch availability via TMDB is grouped by subscription, free, ads, rental and purchase for India (default), US, UK, Canada, Australia, Singapore and UAE. The date is the snapshot time. Links open TMDB for current options. Details become eligible for refresh after seven days.
- The featured cover retains a single, stable-height cinematic stage. It shows title, synopsis and rating on the artwork for just over four seconds before a connection- and visibility-aware muted preview (up to twenty seconds). A compact dock keeps the title and controls outside the YouTube viewport during playback. The still artwork returns immediately when the preview finishes, fails, or is disabled. Manual trailer playback is not time-limited.
- The hero and movie dialog use a single visible YouTube player with native sound controls. Autoplay starts muted when network estimates indicate 4G, at least 5 Mbps and at most 200 ms RTT. Reduced motion, data saving, missing estimates and a remembered static-image preference suppress autoplay. Missing trailers keep the artwork. Failed embeds retain a YouTube link.
- After a rating, Discover reuses the hybrid ranker to blend content, audience overlap, latent factors and popularity across available signals. It excludes library entries, separates draft and member inputs, and shows up to eight picks on the unfiltered first page. Three stars is neutral for content matching.
- Search includes editable prompts and a choice of hybrid or keyword retrieval. The account panel, filters and slideshow controls share the red and white theme.
