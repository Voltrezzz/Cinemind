# Cinemind

**A movie discovery and recommendation engine.**

Cinemind is a portfolio project that develops from a searchable movie catalog into a personalized, explainable recommendation system. **Phases 1–4 are implemented:** catalog foundation, content recommendations, semantic movie search, and personalization. Retrieval-grounded explanations are planned next.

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

Try opening **The Last Signal**, rating it 5/5, and opening **For you**. Remove a rating by choosing **Not rated**. See the [Phase 4 guide](docs/phase-4.md) for the formula, sessions, and deployment limitations.

## Run locally

### Hosted preview (GitHub Pages)

The [Cinemind preview](https://voltrezzz.github.io/Cinemind/) uses six fictional demo records and recommendations precomputed by the same Python TF-IDF engine. It also has browser-based semantic search, which downloads a public model and performs inference locally. Search queries are not sent to a text-generation API. Ratings and watchlists stay in browser local storage; no account is created. The preview does not fetch live TMDB data or run Python on GitHub Pages.

Regenerate the static site from the project root:

```powershell
uv run python -m cinemind.export_preview
node --test tests/test_preview.mjs tests/test_semantic.mjs tests/test_personalization.mjs
```

Publish the `main` branch's `/docs` folder in GitHub Pages settings. To view the same output locally, run `uv run python -m http.server 8001 --directory docs --bind 127.0.0.1` and open http://127.0.0.1:8001/.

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
| web/ | Phase 1 browse/search interface |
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
5. Retrieval-grounded recommendation explanations
6. Full React + TypeScript cinematic frontend
7. Backend optimization, security and reliability
8. Deployment, CI/CD and architecture documentation

## TMDB attribution

This product uses the TMDB API but is not endorsed or certified by TMDB. Movie metadata and artwork belong to their respective rights holders. See [TMDB developer documentation](https://developer.themoviedb.org/docs/getting-started); review current API terms and branding requirements before public deployment.
