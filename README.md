# Cinemind

**A movie discovery and recommendation engine.**

Cinemind is a portfolio project that develops from a searchable movie catalog into a personalized, explainable recommendation system. **Phases 1–8:** live TMDB ingestion is verified in a local copy; React/TypeScript, catalog caching, request hardening, and a test-gated Pages deployment pipeline are implemented. The full app also has a local Docker build. Public production account hosting is not configured.

[Open public Cinemind](https://voltrezzz.github.io/Cinemind/) · [CI/CD runs](https://github.com/Voltrezzz/Cinemind/actions) · [Architecture and deployment guide](docs/phase-8.md) · [Real TMDB catalog publishing](docs/tmdb-pages.md)

**For recruiters:** [Engineering features, algorithms, evidence and roadmap](FEATURES.md). This is the technical feature inventory behind the public interface; it distinguishes completed implementations from planned work.

**Real accounts on Pages:** [Supabase authentication and PostgreSQL setup](docs/phase-32-supabase.md). The static catalog remains public; account creation requires a provisioned Supabase project and verified email delivery.

**Architecture:** [Decision records and data-flow diagram](docs/architecture-decisions.md) explain deployment, database/cache, retrieval and release-integrity trade-offs. The live catalog publishes a [versioned release manifest](https://voltrezzz.github.io/Cinemind/release-manifest.json) when the updated release passes CI.

## Phase 1

- Import real movie metadata from TMDB (discover or title search).
- Store movies and normalized genres in SQLite or PostgreSQL.
- Browse, search titles and descriptions, filter by genre/year/rating, sort and paginate.
- REST API with interactive OpenAPI docs, plus a lightweight catalog interface.
- Offline fictional demo data and automated tests.

## Phase 2

- Rank similar movies using sparse TF-IDF features from plot descriptions and genres.
- Use cosine similarity with explicit genre weighting; exclude the selected movie and candidates with zero feature overlap.
- Show shared genres and influential shared plot terms alongside each recommendation.
- Compare ranking quality with a popularity-only baseline on a reproducible fictional benchmark.
- Keep demo and TMDB movies separate during model fitting.

Select a movie in the catalog interface to see its recommendations. Learn the algorithm and its limitations in [the Phase 2 technical guide](docs/phase-2.md).

## Phase 3

- Use the pretrained MiniLM sentence embedding model to retrieve movies by a natural-language description.
- Index normalized catalog vectors with FAISS IndexFlatIP; cache and refresh the index when movie metadata changes.
- Add a separate semantic search API, similarity scores, and an AI search interface.
- On GitHub Pages, run a quantized ONNX version of the model locally in the browser.
- Compare semantic retrieval against a lexical-overlap baseline with a reproducible evaluation script.

See the [Phase 3 technical guide](docs/phase-3.md) for architecture and limitations.

## Phase 4

- Create a full-app account, sign in and sign out with a server-side session.
- Save movies to a watchlist, rate them from 1 to 5, and view your library.
- Rank unseen movies with a hybrid of signed TF-IDF affinity, catalog ratings and popularity, with a cold-start fallback and evidence from liked/saved films.
- Keep preferences isolated by account; the GitHub Pages preview uses browser-local preferences rather than a real account.

Try opening **The Last Signal**, rating it 5/5, and opening **For you**. Remove a rating with **Clear rating**. See the [Phase 4 guide](docs/phase-4.md) for the formula, sessions, and deployment limitations.

## Phase 5

- Explain similar films with shared genres, plot words, literal synopsis excerpts and source movie IDs.
- Decompose cosine similarity into genre and plot contributions; display similarity as a readable percentage without implying a probability of enjoyment.
- Explain personalized ranking using the strongest positive and negative preference signals, with catalog evidence.
- Update the existing interface with a dark crimson palette, interactive stars and an expanded details view.

See the [Phase 5 guide](docs/phase-5.md). The explanations are deterministic, extractive and retrieval-grounded, not LLM-generated RAG.

## Run locally

### Phase 7: performance and API hardening

The backend reuses a fitted content model until a successful catalog import changes the database revision; personal ranking remains account-specific. Source-specific semantic indexes avoid re-embedding when switching between real and demo catalogs. API request limits, bounded body buffering, security response headers and an HTTPS-only cookie option are described in [the Phase 7 guide](docs/phase-7.md).

Run a local model timing and ranking parity diagnostic after importing real movies:

```powershell
uv run python -m cinemind.benchmark --source tmdb
```

The benchmark compares fitting per query with reusing a trained TF-IDF model. It is not end-to-end HTTP latency or relevance accuracy. A separate existing SQLite catalog can be tested without modification using `--sqlite-readonly PATH`.

### Phase 6: React frontend with real TMDB movies

1. Sign in to TMDB and request API access at [TMDB API settings](https://www.themoviedb.org/settings/api). Review its terms and provide accurate application/portfolio details. Copy the **API Read Access Token**, not a short API key.
2. Copy `.env.example` to `.env` if it does not already exist. Set `TMDB_ACCESS_TOKEN` in `.env` locally. The file is ignored by Git. Shell values override `.env` values. Never put your token in a frontend environment variable or public repository.
3. From the project root, import real movies (this command uses the standard library, so no web server dependencies are needed):

```powershell
uv run --no-project python -m cinemind import-tmdb --pages 10
```

4. Install and build the new frontend in a terminal with npm registry access, then start the application:

```powershell
npm --prefix frontend install
npm --prefix frontend run build
uv sync --extra test
uv run uvicorn cinemind.api:app --reload
```

Open **http://127.0.0.1:8000/**. FastAPI serves the React build when present, otherwise the working Phase 5 interface. Real TMDB records take priority over demo records; the React UI offers a distinct catalog selector. The importer does not need to be rerun on every search. Use `--query "Interstellar" --pages 1` to import particular titles.

For frontend development, keep the Python API running and use `npm --prefix frontend run dev` for the Vite server. For a browser-only demo (fictional fixtures, no Python server), run `npm --prefix frontend run dev:demo`. `npm --prefix frontend run build:demo` builds a separate `frontend/dist-demo` output, not a production backend. Phase 8 deploys this demo-only output through GitHub Actions after validation on `main`.

The React typecheck and both normal and demo builds passed in [GitHub Actions](https://github.com/Voltrezzz/Cinemind/actions/runs/50868776784). Phase 8 adds browser and container integration checks to the validation pipeline. The Phase 5 static export stays independently runnable. See [the Phase 6 guide](docs/phase-6.md).

### Hosted preview (GitHub Pages)

**Real TMDB release:** the current workflow imports popular, top-rated, Tamil and Hindi movies into a temporary SQLite database, exports metadata and fitted TF-IDF vectors, validates the real-catalog React build, then deploys it. Configure the repository's private Actions secret `TMDB_ACCESS_TOKEN`. No token or private database is published. The site refreshes on pushes and weekly; a failed or missing import blocks deployment. See [the real catalog publishing guide](docs/tmdb-pages.md).

The public version searches the imported catalog, rather than the entire live TMDB API. Similar films and personalized rankings are calculated on demand, and preferences are saved locally in each browser. Actual server-side accounts still require the full FastAPI service on a separate host.

The following describes the legacy fictional demo export retained for tests and offline development:

The [Cinemind preview](https://voltrezzz.github.io/Cinemind/) uses six fictional demo records and recommendations precomputed by the same Python TF-IDF engine. It also has browser-based semantic search, which downloads a public model and performs inference locally. Search queries are not sent to a text-generation API. Ratings and watchlists stay in browser local storage; no account is created. The preview does not fetch live TMDB data or run Python on GitHub Pages.

The Pages source is **GitHub Actions**. Changes pushed to `main` run tests, builds, container smoke checks and browser checks before publishing the React demo. The legacy `/docs` static export can also be regenerated from the project root:

```powershell
uv run python -m cinemind.export_preview
node --test tests/test_preview.mjs tests/test_semantic.mjs tests/test_personalization.mjs
```

To view the legacy export locally, run `uv run python -m http.server 8001 --directory docs --bind 127.0.0.1` and open http://127.0.0.1:8001/.

### Phase 8: local container (optional)

With Docker Desktop running, use the private `.env` described above and a persistent named volume:

```powershell
docker build -t cinemind:local .
docker run -d --name cinemind -p 127.0.0.1:8000:8000 --env-file .env -v cinemind_data:/app/data cinemind:local
docker exec cinemind python -m cinemind import-tmdb --pages 10
```

Open http://127.0.0.1:8000/. This creates a separate database and does not alter an existing native database. The default image omits Python semantic extras. No additional hosting account or paid service is necessary for local use. Read the [deployment guide](docs/phase-8.md) before upgrading or exposing a service publicly.

### Full application

Requires Python 3.11+ and optionally [uv](https://docs.astral.sh/uv/). The following commands use uv on Windows PowerShell:

```powershell
uv sync --extra test
uv run python -m cinemind seed-demo
uv run uvicorn cinemind.api:app --reload
```

Open **http://127.0.0.1:8000/** to browse the fictional demo catalog or **http://127.0.0.1:8000/docs** to explore the API.

### Enable Python semantic search

Use Python 3.12 with the optional ML dependencies for best native-wheel compatibility. First search downloads the embedding model; subsequent searches reuse it and a cached catalog index.

```powershell
uv sync --python 3.12 --extra semantic --extra test
uv run python -m cinemind seed-demo
uv run uvicorn cinemind.api:app --reload
```

Enter a description in **Search by meaning**, or call `/api/semantic-search?q=a+film+about+time+travel&limit=5`. If the optional dependencies or model are unavailable, the API returns a 503 and regular catalog search stays usable.

To run the learned-model evaluation, after installing the semantic extra:

```powershell
uv run --extra semantic python -m cinemind.semantic_evaluation
```

Alternatively, with an installed Python:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[test]"
.\.venv\Scripts\python.exe -m cinemind seed-demo
.\.venv\Scripts\python.exe -m uvicorn cinemind.api:app --reload
```

## Import actual movies

1. Create a TMDB account and request an **API Read Access Token** in [TMDB API settings](https://www.themoviedb.org/settings/api).
2. Set the token in your terminal. Never commit the token.
3. Use a separate database for actual movie data so demo fixtures are not mixed in.

```powershell
$env:TMDB_ACCESS_TOKEN = "YOUR_TMDB_READ_ACCESS_TOKEN"
$env:DATABASE_URL = "sqlite:///data/movies.db"
uv run python -m cinemind import-tmdb --pages 5
uv run python -m cinemind import-tmdb --query "Interstellar" --pages 1
uv run uvicorn cinemind.api:app --reload
```

Each import updates existing records by TMDB ID rather than creating duplicates. Imports intentionally cap pages per run at 50; already persisted pages remain available if a later request fails. Search covers imported movies, not the entire TMDB catalog. The token stays on the server; real poster images come from TMDB's image service.

## Film diary and shared accounts

The public Pages build supports half-star ratings and a separate Watched category in browser storage. The full React/FastAPI deployment additionally supports persistent personal accounts, mutual friend requests, watched/rated activity, explicit film suggestions and anonymous community rating histograms. These need a persistent database and an HTTPS-hosted same-origin server; GitHub Pages by itself cannot share state between users. See [Phase 30](docs/phase-30-social-and-search.md).

### Optional hosted social edition

[Deploy account server on Render](https://render.com/deploy?repo=https%3A%2F%2Fgithub.com%2FVoltrezzz%2FCinemind) using the checked-in free web-service Blueprint and a persistent PostgreSQL connection string. Read [hosted deployment instructions](docs/hosted-accounts.md) first. No paid database, persistent disk or provider credential is created by the Blueprint.

## PostgreSQL (optional)

SQLite is the zero-setup development default. To use the PostgreSQL adapter, install Docker and the optional Python dependency, then choose a local password. Use a URL-safe password for the connection string (or URL-encode its special characters).

```powershell
$env:POSTGRES_PASSWORD = "choose-a-local-password"
docker compose up -d db
uv sync --extra postgres --extra test
$env:DATABASE_URL = "postgresql://cinemind:${env:POSTGRES_PASSWORD}@localhost:5432/cinemind"
uv run python -m cinemind init
uv run python -m cinemind seed-demo
uv run uvicorn cinemind.api:app --reload
```

The PostgreSQL database is persisted in a Docker volume and its port is bound only to localhost.

## API

| Method | Route | Purpose |
|---|---|---|
| GET | /api/health | Check database connectivity |
| GET | /api/genres | List available genres |
| GET | /api/movies | Search, filter and paginate |
| GET | /api/movies/{id} | Display one movie |
| GET | /api/movies/{id}/recommendations?limit=10 | Similar movies with cosine scores and feature evidence |
| GET | /api/semantic-search?q=description&limit=10 | Natural-language search with dense embedding similarity |
| POST | /api/auth/register, /api/auth/login | Create account or start session |
| POST | /api/auth/logout | Revoke current session |
| GET | /api/me, /api/me/preferences | Current profile and saved/rated movies |
| PUT | /api/me/preferences/{movie_id} | Set rating and watchlist state |
| GET | /api/me/recommendations | Hybrid personalized recommendations |

For account mutations, send `X-Cinemind-Action: 1` along with JSON and the current session cookie. Preference bodies are `{"rating": 5, "watchlisted": true}` with `rating: null` to clear. The account API is development-only until production security and HTTP integration testing are complete.

`/api/movies?q=signal&genre=Thriller&min_rating=8&sort=rating&page=1&page_size=12`

Supported sorting: `popular` (vote count), `rating`, `newest`, `title`. Ratings are out of 10. Movie IDs below zero represent fictional demo records only.

## Architecture

```text
TMDB API  -->  Import CLI  -->  Normalization  -->  Catalog DB
                                                    |
Browser   <--  FastAPI REST endpoints  <------------+
```

| Module | Responsibility |
|---|---|
| cinemind/tmdb.py | Authenticated requests, pagination and metadata normalization |
| cinemind/catalog.py | Relational schema, transactional upsert, parameterized SQL queries |
| cinemind/api.py | HTTP validation, REST routes, static UI |
| cinemind/models.py | Movie model and response shape |
| cinemind/demo.py | Clearly labeled fictional fixtures |
| cinemind/recommendation.py | Tokenization, sparse TF-IDF, exact cosine ranking |
| cinemind/evaluation.py | Precision, recall, MRR and baseline benchmark |
| cinemind/semantic.py | MiniLM encoder, FAISS vector index, cached semantic retrieval |
| cinemind/semantic_evaluation.py | Semantic versus lexical query evaluation |
| cinemind/profiles.py | Account, revoked/expiring session and preference persistence |
| cinemind/personalization.py | Signed user affinity, popularity and quality blend |
| cinemind/explanations.py | Literal synopsis evidence and similarity contribution breakdown |
| web/ | Working legacy browse/search interface and reusable browser demo adapters |
| frontend/ | Phase 6 React/TypeScript frontend source and build configuration |
| tests/ | Database, mocked provider and API tests |

## Tests

```powershell
uv run --extra test python -m unittest discover -s tests -v
```

The core tests need only Python's standard library. API tests use FastAPI and httpx and are skipped when those are unavailable. See [PROGRESS.md](PROGRESS.md) for validation status and what remains.

Run the reproducible Phase 2 smoke benchmark:

```powershell
uv run python -m cinemind.evaluation
```

## Roadmap

1. Catalog foundation (this milestone)
2. Content-based TF-IDF and cosine similarity recommendation engine with evaluation (implemented; real-data evaluation pending)
3. Semantic search with embeddings and vector retrieval (implemented; real-data evaluation pending)
4. Personalization, accounts and hybrid ranking (implemented; HTTP and real-data evaluation pending)
5. Retrieval-grounded recommendation explanations (implemented; real-data evaluation pending)
6. Full React + TypeScript cinematic frontend and expanded TMDB integration (live import verified locally, build passed in CI; visual check pending)
7. Backend optimization, security and reliability (implemented local safeguards and benchmark; production security review pending)
8. Deployment, CI/CD and architecture documentation

## TMDB attribution

This product uses the TMDB API but is not endorsed or certified by TMDB. Movie metadata and artwork belong to their respective rights holders. See [TMDB developer documentation](https://developer.themoviedb.org/docs/getting-started); review current API terms and branding requirements before public deployment.
