# Hosted Cinemind account server

The static GitHub Pages version is independent and remains available. The optional same-origin hosted React/FastAPI service adds authenticated accounts, friends, persistent watched diaries, community rating distribution and suggestions. PostgreSQL stores all private data; it never becomes a Pages artifact.

## Free-tier option (review current provider limits before deploying)

1. Create a PostgreSQL project using an approved plan (e.g. [Neon](https://console.neon.tech/), Free if available). Use a dedicated Cinemind database, not an unrelated existing database. Copy its direct or pooled PostgreSQL connection string with TLS enabled into the hosting provider's private environment field. Never paste it into chat, GitHub files, browser JavaScript or screenshots.
2. Open [Deploy Cinemind accounts on Render](https://render.com/deploy?repo=https%3A%2F%2Fgithub.com%2FVoltrezzz%2FCinemind) and sign in/authorize only this repository if prompted. Review the Blueprint before approving. It creates one free Docker web service, no database or disk. Set DATABASE_URL to your private PostgreSQL connection string in the prompted secret field. Do not select a paid instance.
3. Wait for the Docker build and /api/health. Render provides an external HTTPS origin and PORT; the hosted command uses these. If using a custom domain, set CINEMIND_PUBLIC_ORIGIN to its exact HTTPS origin without a trailing slash. Cookies are Secure and SameSite Strict. If switching the canonical origin, log in again on the new domain.
4. Open the actual service URL shown in the Render dashboard. Register two test users, request a friendship by exact username, accept it using the second account, rate a film in half-stars, mark it seen, send a suggestion and confirm the other account sees only accepted-friend activity. Check that watched entries persist after reload and server restart. Use synthetic test accounts, not actual friends' personal data during setup.
5. Keep using the fast static Pages edition as desired. Local browser ratings and accounts on the hosted service are separate; there is no silent migration or upload of the user's browser history.

## What the launcher does

The fixed source is Cinemind's own HTTPS Pages catalog, release manifest and MovieLens license. Downloads have size/time bounds and don't transmit DB credentials or TMDB tokens. Validate the exact artifact and canonical section hashes, independently validate movie IDs/fields and allowlisted image host paths, and normalize credit details. Import only public metadata inside a locked database transaction. No account record or film ID with saved preferences is deleted, even if an older movie leaves the latest release cohort. Replaying the same canonical catalog doesn't increment the catalog revision. Serve the verified public model snapshot to the hosted client to retain hybrid/LTR, co-liked films, latent taste, search/graph context and Movie Night. Personalization uses authenticated preferences fetched from the account API; inference remains in the browser. The static catalog carries no private profile information.

On cold start the server verifies and imports the current snapshot. If Pages temporarily changes between download files or is unavailable, an already-populated real database remains usable with content/search fallback; on an empty database startup refuses a bad/absent snapshot. Restart/redeploy to pick up a newer release if the service hasn't cold-started. The release manifest is unsigned integrity metadata, not an authenticity signature. Targeted CI scripts test import/replay against the real release and verify preservation of private preferences; a separate isolated two-account Chromium exercise checks end-to-end friends, suggestions, watched history, real rating mean and hybrid ranking.

## Local Docker deployment test

Use a dedicated PostgreSQL database and a real HTTPS origin behind an approved proxy for hosted mode. Ordinary local non-TLS development continues to run the documented docker image CMD or uvicorn with SQLite or PostgreSQL and private TMDB configuration.

    docker build -t cinemind:hosted .
    # Run via your host's private environment mechanism:
    # DATABASE_URL=postgresql://...  (secret)
    # CINEMIND_PUBLIC_ORIGIN=https://your-exact-host.example
    # PORT=8000
    # command: python -m cinemind.hosted

## Limitations and security

Render's free web service can sleep after inactivity and lose local disk contents; a separate persistent PostgreSQL service avoids losing profiles/history. Free-tier quotas and eligibility can change. Verify current price and limits on both provider dashboards. The Render service definition is free but this is not a promise of unlimited uptime or capacity. Don't upgrade or add a paid resource without approval. No external service has been created simply by committing the Blueprint.

Rate limits remain process-local and may be shared by visitors behind the same proxy; the server does not trust arbitrary forwarded headers. Backups, account recovery, moderation, observability, distributed rate limiting, license review and a production security audit are future work. Do not expose a public production service until validated on its actual host.

Official documentation: [Render Blueprint reference](https://render.com/docs/blueprint-spec), [Render free service limitations](https://render.com/docs/free), [Neon plans](https://neon.com/docs/introduction/plans), [Neon secure connections](https://neon.com/docs/connect/connect-securely).
