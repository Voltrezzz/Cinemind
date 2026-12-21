# Phase 7 - Performance, security and reliability

## Architecture and caching

Catalog imports update a monotonic revision counter in the same database transaction as the movies and genres. Each API process maintains fitted TF-IDF models (one per source) under a lock. A changed revision discards old models before the next lookup. This is a model cache, not a cache of private user recommendations: a user's ratings and watchlist are read and scored on each request. Separate semantic indexes avoid rebuilding the same embedding index merely because the user switched between the TMDB and fictional catalogs. Imports performed outside the application must update the revision or restart the API process.

Source/rating/popularity/year and session-expiry indexes support common database operations. Library movie metadata is loaded in batches of at most 500 IDs instead of one lookup per preference. SQLite migrations add a revision table and indexes without replacing the existing movies or account tables. PostgreSQL uses compatible statements but has not been exercised in this environment. Catalog changes during an in-flight request may still be reflected on the subsequent request rather than immediately.

## Request hardening

- Bounded, in-process sliding windows using the ASGI server's peer IP, not trusting an arbitrary forwarded header in middleware. Authentication: 10/minute; semantic search: 12/minute; recommendations: 90/minute; other API requests: 180/minute. A rejected request has HTTP 429 and `Retry-After`.
- API mutation bodies are buffered only up to 16 KiB, including chunked requests (413 when exceeded). Private mutations still require the exact custom action header; response caching is disabled on private paths.
- `nosniff`, frame-denial and referrer policy response headers; a same-origin frontend CSP permits local scripts, inline styles and TMDB image assets. The OpenAPI docs are separate from the frontend CSP.
- Existing password hashing, opaque hashed session tokens, expiration and revocation remain in use. Set `CINEMIND_SECURE_COOKIES=true` **only when serving exclusively through HTTPS**, including through a correctly configured trusted proxy. Cookies are also secure on an HTTPS request. Session clearing uses matching cookie attributes.

These are single-process development safeguards. They are not sufficient for exposing the application to arbitrary internet traffic. Production needs ingress-level body/connection limits, distributed rate limiting and abuse controls, TLS and explicitly trusted proxy addresses, database backups, monitoring, account recovery, security review and live multi-worker tests. An in-process limit can be reset by restarting the app and is not shared across workers. No production security certification is claimed.

## Real-catalog diagnostic

On the user's separate local SQLite database, a read-only query found 194 unique TMDB movies after 200 upsert operations. A 20-query diagnostic (top five) measured 8.118 ms median for refitting and ranking, versus 0.822 ms median for reusing a fitted model. Results matched exactly for all sampled queries. This indicates about 9.9x improvement for this particular CPU-side model operation; times vary by machine and workload. It does not measure database/HTTP round trips, semantic inference, or the correctness of recommendations against human relevance labels.

Reproduce with `uv run python -m cinemind.benchmark --source tmdb` or read a separate database without modifying it: `uv run python -m cinemind.benchmark --source tmdb --sqlite-readonly PATH`. The benchmark prints only counts, timings and parity-not movie metadata, credentials or account data.

## Validation

Core tests cover cache reuse and import invalidation, catalog source isolation, batched movie retrieval, semantic cache separation, security limits, streamed body rejection, headers and ranking parity. HTTP integration was blocked locally by Windows asyncio loopback-socket creation, but the [GitHub Actions validation run](https://github.com/Voltrezzz/Cinemind/actions/runs/50868776784) passed all 52 Python tests including HTTP, all 10 JavaScript tests, the React typecheck, and normal/demo builds. The workflow uses no TMDB credentials and does not deploy anything. Independent real-world relevance labels, real semantic inference, PostgreSQL and rendered React browser validation still require verification.

