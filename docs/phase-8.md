# Phase 8 — Deployment and architecture

## Two deployment modes

| | Public portfolio preview | Full local application |
|---|---|---|
| Frontend | React/Vite demo build | React/Vite normal build |
| Backend | None; static adapters | FastAPI/Uvicorn |
| Catalog | Six explicitly fictional fixtures | Imported TMDB metadata in SQLite or PostgreSQL |
| Preferences | Browser-local storage | Server-side account, sessions and ratings |
| Semantic retrieval | Quantized browser model download | Optional MiniLM/FAISS Python packages |
| TMDB API credentials | Never required or included | Private environment only |

## Architecture

```mermaid
flowchart LR
    TMDB[TMDB API] -->|Private token; offline import| Import[Python CLI importer]
    Import --> DB[(SQLite / PostgreSQL)]
    UI[React TypeScript UI] -->|Same-origin HTTP| API[FastAPI]
    API --> DB
    API --> Cache[Revision-keyed model cache]
    Cache --> TFIDF[TF-IDF + cosine]
    API --> Embeddings[Optional MiniLM + FAISS]
    API --> Personal[Preference-weighted ranking]
    TFIDF --> Evidence[Extractive evidence]
    Personal --> Evidence
    Evidence --> API
```

The import and query paths are independent: ordinary browsing and ranking work against the stored catalog without a TMDB API request. The semantic index and content cache are scoped by movie source and catalog revision. Account recommendations use each authenticated user's own preferences. Ratings are on a 1–5 scale, audience ratings on a 0–10 scale, and pairwise similarity is displayed as a percentage of cosine overlap, not a probability.

```mermaid
flowchart LR
    Code[Commit or pull request] --> Tests[Python and JS tests]
    Tests --> Builds[React normal + demo builds]
    Builds --> Container[Build full-app Docker image]
    Container --> Browser[Chromium smoke tests]
    Browser -->|main only; passed| Artifact[Fictional demo artifact]
    Artifact --> Pages[GitHub Pages HTTPS]
```

The workflow uses no TMDB secret, private database or user account data. Browser screenshots are short-lived artifacts from synthetic fixture tests. The public Pages site builds the `demo` mode from the deterministic exported catalog and publishes only `frontend/dist-demo`; the `/docs` preview is retained as a legacy offline fallback. The GitHub Pages publishing source is now **GitHub Actions** rather than the `main/docs` folder. Only a successful main-branch job may deploy. Pull requests validate without publishing.

## Run the container (local/staging only)

Install Docker Desktop if needed, then open the project root in PowerShell. The container builds the React frontend and runs a single non-root Python process. All application code in the image is copied from an allowlisted source tree, with no `.env` or database. The named volume preserves the database across container restarts.

```powershell
docker build -t cinemind:local .
docker run -d --name cinemind -p 127.0.0.1:8000:8000 --env-file .env -v cinemind_data:/app/data cinemind:local
docker exec cinemind python -m cinemind import-tmdb --pages 10
```

The `.env` file must contain `TMDB_ACCESS_TOKEN=your_actual_token` and `DATABASE_URL=sqlite:///data/cinemind.db`. Use `CINEMIND_SECURE_COOKIES=false` for local HTTP. Never put the token in the command history, a screenshot, a Docker build argument or a frontend variable. If you prefer fictional data, omit `--env-file .env` and use `docker exec cinemind python -m cinemind seed-demo`. The volume is a **new** database; your existing downloaded database remains untouched.

Open `http://127.0.0.1:8000/` or inspect `/api/health` and `/docs`. Stop with `docker stop cinemind` and restart with `docker start cinemind`. To upgrade, first make a backup of the volume and stop/remove **only the container**, not the persistent volume; rebuild and repeat the run command using the same volume. The base image includes optional PostgreSQL support but not the much larger Python semantic-model dependencies; ordinary search and recommendations still work if semantic search is unavailable.

## Validation and rollback

- [Verified release run 51583437992](https://github.com/Voltrezzz/Cinemind/actions/runs/51583437992) passed all 52 Python tests, 10 JavaScript tests, both React builds, the Docker image build, both Chromium smoke flows and GitHub Pages deployment. [Browser screenshots artifact](https://github.com/Voltrezzz/Cinemind/actions/runs/51583437992/artifacts/17767101709) is available for seven days. These checks use only fictional fixtures; live TMDB ingestion was verified separately in Phase 6.
- [Actions runs](https://github.com/Voltrezzz/Cinemind/actions) report tests, build and deployment status, with browser screenshots attached when available.
- The browser smoke checks catalog rendering, title search, details, percentage explanations, stars, watchlist persistence, personalized ranking, account registration/sign-out on the isolated full-app container, and mobile overflow. The static browser must make no `/api/` calls.
- Failed tests prevent deployment. Keep the previous working site live; to roll back, revert the identified bad commit in Git or re-run a known-good deployment workflow. Do not roll back a database schema blindly: back up first and test migrations against a copy.
- The native Windows development commands in the README remain supported; Docker is optional.

## Before a public full-stack deployment

The Pages demo is public; the Docker service is not a production authentication deployment. A separate host and explicit deployment decision are needed to make the real TMDB-backed service public. Do not expose port 8000 on the public internet with these local commands. Before enabling real accounts: review provider terms and TMDB attribution, configure TLS and trusted proxy headers, secure cookies, ingress limits and shared rate limiting, managed persistent database backups, secrets rotation, account recovery, security review, observability and load testing. Test PostgreSQL and the actual embedding model; benchmark independent labeled real-movie relevance. Dependency ranges are not locked to exact versions yet. CI verifies builds at the time it runs rather than promising byte-identical reproducibility.

No paid hosting or additional cloud account was selected. The existing private API token and imported database are not copied to Pages or GitHub Actions.
