# Phase 19 — Incremental and resumable TMDB ingestion (C1)

## Architecture

`cinemind.ingestion` defines a versioned feed fingerprint (SHA-256 of canonical feed configuration), scan generation, feed index, next-page cursor, aggregate counters and generation-specific cohort membership. A new scan is created only after a completed scan; any partially completed generation resumes. The operator can bound requests with `--page-budget` (up to 200 pages per invocation). Each feed is bounded to at most 50 pages. The default public feeds retain popular, highly rated (minimum votes), Tamil and Hindi discovery routes. Legacy `import-tmdb` remains compatible; the new CLI command is `sync-tmdb`.

- Fetch the provider page outside the database transaction. Validate page number, result envelope, IDs, titles, bounded ratings/votes and source; skip provider-marked adult records. A malformed page does not advance its cursor.
- Write inside one transaction: acquire SQLite `BEGIN IMMEDIATE` or PostgreSQL revision-row `FOR UPDATE` lock; compare the expected checkpoint to the current row; deduplicate the batch by movie ID; load existing metadata/genres in bounded batch queries; insert new rows or update only differing metadata. Replace genre edges only if they changed. Increment the global model-cache revision only if the catalog changed. Insert generation membership and advance the cursor in the same transaction. A failed write rolls back metadata, membership, revision and cursor together. A stale worker must retry from the new cursor rather than commit stale data.
- Calculate received, inserted, updated, unchanged and within-page duplicate counts per generation. On replay, exact normalized metadata is a no-op, including the model-cache revision. Repeated IDs across feeds count as unchanged when metadata match; differing metadata may count as updates. Old movie records and viewer preferences are not deleted simply because a title left a discovery feed. Only the current *complete generation's membership* is used for public export. Earlier membership is retained during the next generation but movie metadata is not an immutable historical version.
- Retry HTTP 408, 429 and transient 5xx responses, connection errors and malformed JSON with capped exponential backoff and jitter, maximum four attempts by default. Respect numeric/HTTP-date `Retry-After`; if the wait exceeds 60 seconds, abort rather than ignoring the limit. Auth and other terminal HTTP errors fail immediately. Log sanitized error messages and request/retry counters, not the API token. Provider docs: [rate limiting](https://developer.themoviedb.org/docs/rate-limiting), [error codes](https://developer.themoviedb.org/docs/errors).

## Local commands

```powershell
# Existing private .env and DATABASE_URL are reused.
uv run python -m cinemind sync-tmdb --pages 20 --page-budget 3
uv run python -m cinemind sync-tmdb --pages 20
# Single title-search feed (independent checkpoint fingerprint):
uv run python -m cinemind sync-tmdb --pages 5 --query "Dune" --page-budget 2
```

Use the same feed settings to resume. A completed generation normally starts a new scan on the next invocation; `--resume` makes a completed checkpoint a no-op. The local database may also contain accounts and demo movies; the delta writer leaves them intact.

## Public release integration

CI restores a versioned `actions/cache` entry containing only the dedicated public metadata SQLite database. This file is not the local application database; public initialization refuses account tables, and creates no profile/session/preferences tables. It is cached because its content is public provider metadata, not credentials. The release deliberately commits three real discovery pages, exits, then resumes via a new Python process. Only a fully completed generation can atomically replace `catalog.json`. CI verifies a no-op exact replay of the actual cohort against the database revision, regenerates model artifacts, runs the browser/catalog gates, saves the validated metadata checkpoint and deploys only the static artifact. A cache miss/eviction is safe: initialize a new generation. An unsuccessful CI release does not save a new validated checkpoint; the last saved successful cache is the fallback. The public metadata JSON contains aggregate ingestion counters, never the database or account data.

## Limitations

This is incremental **persistence and resumable bounded discovery**, not a complete provider change-data-capture stream. New refresh generations still retrieve the bounded discovery pages, allowing newly popular titles and vote changes to enter the cohort. TMDB pagination is mutable; cursor replay is transactionally safe locally but cannot guarantee a frozen remote ordering or capture every provider change. The provider also offers a global [movie changes list](https://developer.themoviedb.org/reference/changes-movie-list); this phase does not consume that unbounded global stream or infer deletion from absence. PostgreSQL locking code is implemented but the current local/demo/Pages CI exercises SQLite, not a deployed PostgreSQL instance. Public cache retention is best effort, not a durable database service. To avoid stale metadata, run a fresh scan periodically; currently GitHub Actions refreshes weekly and on approved main-branch changes.

## Tests

`python -m unittest discover -s tests -p 'test_ingestion.py' -v` covers process restart, budget, idempotent replay/cache revision, changed metadata and genres, cohort drift, network & malformed-page failures, atomic rollback, stale cursor conflict, feed fingerprint, public database isolation, bounded retry and Retry-After. Existing catalog/API/cache tests verify compatibility.

## Real release evidence

The [first release run](https://github.com/Voltrezzz/Cinemind/actions/runs/51742198742) began with a cache miss. The first process committed 3 pages / 60 records and wrote the page-4 cursor; a second process resumed and committed the remaining 32 pages in generation 1. The completed cohort contained 636 real TMDB movies from 700 received records (636 inserts, 15 updates, 49 unchanged, zero within-page duplicates). Replaying the exact stored 636 records caused zero inserts/updates and preserved revision 35. The 88 Python and 26 JavaScript tests, frontend/container builds, real catalog browser checks and Pages deployment all passed. The public checkpoint cache was saved. [Aggregate run report](evaluation/phase-19-ingestion.json).

The [warm release](https://github.com/Voltrezzz/Cinemind/actions/runs/51788717517) restored the exact first-run cache, generated a fresh cohort (generation 2), resumed at page 4 and received 700 records: 6 inserts, 163 changed records and 531 unchanged. Its 638-film exact replay performed zero inserts or updates and preserved revision 64. CI saved the new cache and deployed Pages. [Warm evidence](evaluation/phases-20-24-release.json). This establishes warm cache restoration and delta persistence on the observed release, not guaranteed cache availability or network savings.
