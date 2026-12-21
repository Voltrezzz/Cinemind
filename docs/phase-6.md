# Phase 6 - React frontend and TMDB integration

## Runtime architecture

```text
TMDB API (Bearer token) -> Python import CLI -> SQLite / PostgreSQL
                                                  |
                                                  v
React + TypeScript <---- same-origin FastAPI catalog, profiles, recommendations
```

The token is read exclusively by Python from the shell or the ignored project `.env`. Frontend code receives public movie metadata and image URLs, never the credential. Existing database rows and profile preferences are preserved. On initialization the catalog adds a nullable `backdrop_path` field to older databases, supporting cinematic TMDB images without recreating the database. Image paths are validated and built on the fixed TMDB image host.

`GET /api/catalog` reports counts for each source and the preferred available source. The movies and genres endpoints accept `source=auto|tmdb|demo`. Auto prefers TMDB; explicit requests stay isolated. Semantic search and personalized rankings already support this distinction. The new UI labels fictional fixtures and shows a setup hint if the real catalog is empty. The local import CLI remains the controlled ingestion path, rather than exposing an unauthenticated public endpoint that can spend the TMDB token's request allowance.

## Setup and build

Copy `.env.example` to `.env` if needed, set the API Read Access Token privately, then use the setup commands in the root README. The new React app uses Vite and TypeScript. A successful `npm --prefix frontend run build` produces `frontend/dist`; restart the Python app after building so it serves the compiled assets. FastAPI retains the existing Phase 5 interface when no compiled build is present. `npm --prefix frontend run dev` proxies `/api` to the local backend. Demo build mode reuses the Python-exported fictional fixtures, existing local preference storage, and browser model, with no provider token.

## UI and features

- Responsive charcoal/crimson cinematic design with an imported backdrop or poster hero and movie discovery grid.
- Source selector, keyword/genre/year/rating/sort filters, pagination, semantic search, profiles, library, and personalized recommendations.
- Movie dialog with audience stars and numeric rating, interactive personal stars and clearing, watchlist, related movies with actual percentage similarity, score breakdown, and synopsis evidence.
- Provider image loading includes a fallback for missing posters. No fictional poster artwork is passed off as a real movie.

## Verification status

Core Python and reusable browser adapter tests exercise source isolation, existing database migration, safe image URLs, `.env` precedence, and mocked TMDB payloads along with earlier recommendation logic. The React source and configuration are authored, but npm registry access was denied and no local package cache was available; the Vite/React build and full frontend typecheck have not run. The user successfully imported real TMDB movies in a separate downloaded copy; a read-only query verified 194 unique records. The public GitHub Pages demo remains the Phase 5 exported site until the new frontend is built and intentionally deployed. Do not describe the Phase 6 frontend as fully tested or production-ready until these checks succeed.
