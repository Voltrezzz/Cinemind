# Real TMDB catalog on GitHub Pages

The public site no longer needs fictional fixtures. A successful release uses real movie metadata from TMDB and a compact TF-IDF vector catalog generated from a temporary SQLite database. Browser code ranks related movies and user preferences against the same vectors as the Python backend. It does not call TMDB directly, and no TMDB credential is bundled into the site.

## One-time setup

1. In your TMDB account, copy the **API Read Access Token** (the long bearer token). Do not put it in JavaScript, commit it, or paste it into chat.
2. Open [the repository's new Actions secret page](https://github.com/Voltrezzz/Cinemind/settings/secrets/actions/new). Name the secret `TMDB_ACCESS_TOKEN` and paste the token into the secret value.
3. Open [Validate Cinemind](https://github.com/Voltrezzz/Cinemind/actions/workflows/validate.yml), choose Run workflow, and select `main`. Pushes to main and a weekly schedule also trigger the build.
4. After the real-catalog smoke checks and deploy job pass, open [Cinemind](https://voltrezzz.github.io/Cinemind/).

The importer requests 20 popular-movie pages, five top-rated pages and five pages each for Tamil and Hindi cinema, deduplicating by TMDB ID. The exact record count changes over time. Only provider-returned metadata is included. The updated date is displayed in the interface. Failed imports block publication; the existing deployment remains available instead of substituting fixtures.

## How the website works

- Title and synopsis search, genre/year/rating filtering, pagination, posters and backdrops are based on real movie records.
- Recommendations and evidence run directly on the exported fitted sparse vectors; no massive pairwise recommendation payload is necessary.
- Stars, watchlists and personalized recommendations persist in browser local storage, separate from the old demo preferences.
- AI search downloads a small pretrained model on first use and computes embeddings in batches in the browser. Model download and inference performance depend on the browser and connection.
- TMDB is credited on the site. This is a non-commercial portfolio project.

GitHub Pages is a static host. The published catalog is a periodically refreshed **database export**, not a live SQL server. The full FastAPI application continues to support local SQLite/PostgreSQL and real server-side accounts. If cross-device sign-in or direct queries across the entire TMDB catalog become necessary, deploy the existing backend on a separate application host with a managed persistent database.

## Local testing with your own token

With a private `.env` containing `TMDB_ACCESS_TOKEN=...` and an internet connection:

```powershell
npm --prefix frontend install
npm --prefix frontend run build:catalog
uv run --no-project python -m cinemind.export_tmdb_catalog --pages 20 --output frontend/dist-catalog/catalog.json
uv run --no-project python -m http.server 8001 --directory frontend/dist-catalog --bind 127.0.0.1
```

Open http://127.0.0.1:8001/. The output directory is ignored, and no private databases or account information are exported.
