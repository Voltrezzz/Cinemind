# Phase 30 — Responsive hybrid search and social film diary

## Search reliability

The React application now uses a dedicated module Web Worker for Transformers.js loading, ONNX/WASM initialization, catalog embeddings and dense ranking. Inference uses one WASM thread. A 12-second soft deadline returns the existing BM25 keyword fallback; only one warmup/search job may run at a time. The worker can finish preparing in the background for a later search; a 180-second hard deadline terminates a hung worker and permits a retry. Aborted requests cannot overwrite current results. No fake dense matches are returned. Download completion and initialization are separate progress states.

The real catalog still uses the same model, corpus and rank fusion. These changes target responsiveness, not retrieval quality. Worker timeout, late completion and cancellation have deterministic tests; an actual slow/limited browser may still fall back to lexical search.

## Film diary

Personal ratings now accept 0.5–5.0 in half-star increments. Half-star targets are keyboard accessible. The watched flag is independent of rating and watchlist: a watched-only record persists and is excluded from unseen recommendations. A separate Watched view tracks seen films. Existing browser-local preferences remain valid; account migration v2 preserves old ratings and watchlists. Existing ratings are not assumed to mean watched. Whole-star accessibility labels remain compatible with the real-catalog browser regression suite.

## Shared accounts and friends

Full-stack mode uses the existing session-cookie authentication and persistent SQLite or PostgreSQL database. Account migration v2 extends preferences, creates a canonical pair friendship table and private suggestions table. An exact username request must be accepted by its recipient; pending, declined and removed connections cannot see private activity. Accepted friends can view recent watched/rated films and explicitly send movie suggestions; watchlists stay private. Anonymous per-film member ratings are grouped into ten half-star buckets and averaged, separately from TMDB vote averages. No invented members or sample votes.

The static GitHub Pages edition has no server, so it supports local half-stars and watched history but does not pretend to support shared accounts, friends or community aggregates. Deploy the full Docker/FastAPI frontend and PostgreSQL at a single HTTPS origin to enable them for remote visitors. See README for local run and environment variables. The optional hosted launcher automatically imports and verifies the latest public Pages release on boot, preserving old account records. No second TMDB token is needed. Do not expose credentials to the browser. For TLS-terminating ingress, set CINEMIND_PUBLIC_ORIGIN to the exact public HTTPS origin (no trailing slash); the configured origin is checked without trusting arbitrary forwarded headers, and cookies are Secure. Configure DATABASE_URL, CINEMIND_SECURE_COOKIES=true and the private TMDB_ACCESS_TOKEN with the host. A managed host, database URL and provider token configuration are still needed; no external service was provisioned by this phase.

## Validation

New tests cover slow/stalled/aborted worker requests, preservation of older preferences, half-stars and watched-only records, anonymous means and histograms, mutual consent, suggestion permissions and removal; browser smoke checks now rate in half-stars and verify watched history after reload. CI builds and executes API/browser and PostgreSQL coverage. Local package installation is restricted; use CI results for full browser and server verification.
