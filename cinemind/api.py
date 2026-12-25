"""HTTP entry point. Run with: uv run uvicorn cinemind.api:app --reload."""
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool, StrictInt

from .catalog import Catalog
from .config import Settings
from .recommendation import METHOD
from .cache import CatalogModelCache, CatalogResponseCache
from .cursor import StaleCursor
from .security import SecurityMiddleware
from .semantic import MODEL_ID, SEMANTIC_METHOD, SemanticSearch, SemanticUnavailable
from .profiles import Profiles, SESSION_SECONDS
from .personalization import rank_model as personal_rank


COOKIE = "cinemind_session"


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class Preference(BaseModel):
    rating: StrictInt | None = Field(ge=1, le=5)
    watchlisted: StrictBool


def create_app(catalog: Catalog | None = None, semantic: SemanticSearch | None = None,
               settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    db = catalog or Catalog(settings.database_url)
    semantic_search = semantic or SemanticSearch()
    profiles = Profiles(db)
    models = CatalogModelCache(db)
    responses = CatalogResponseCache(db)

    @asynccontextmanager
    async def lifespan(app):
        db.init()
        yield

    app = FastAPI(title="Cinemind Catalog API", version="0.7.0", lifespan=lifespan)
    app.add_middleware(SecurityMiddleware)
    root = Path(__file__).resolve().parents[1]
    static = root / "web"
    frontend = root / "frontend" / "dist"
    built_frontend = (frontend / "index.html").is_file() and (frontend / "assets").is_dir()
    app.mount("/static", StaticFiles(directory=static), name="static")
    if built_frontend:
        app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="frontend-assets")

    def require_profile(request):
        profile = profiles.session(request.cookies.get(COOKIE))
        if not profile:
            raise HTTPException(401, "Sign in first")
        return profile

    def start_session(request, response, profile):
        profiles.logout(request.cookies.get(COOKIE))
        token = profiles.create_session(profile["id"])
        response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                            secure=settings.secure_cookies or request.url.scheme == "https", samesite="strict", path="/")
        return {"username": profile["username"]}

    @app.post("/api/auth/register", status_code=201)
    def register(body: Credentials, request: Request, response: Response):
        try:
            profile = profiles.register(body.username, body.password)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        return start_session(request, response, profile)

    @app.post("/api/auth/login")
    def login(body: Credentials, request: Request, response: Response):
        profile = profiles.authenticate(body.username, body.password)
        if not profile:
            raise HTTPException(401, "Invalid username or password")
        return start_session(request, response, profile)

    @app.post("/api/auth/logout")
    def logout(request: Request, response: Response):
        profiles.logout(request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE, path="/", httponly=True,
                               secure=settings.secure_cookies or request.url.scheme == "https", samesite="strict")
        return {"status": "signed out"}

    @app.get("/api/me")
    def me(request: Request):
        profile = require_profile(request)
        return {"username": profile["username"]}

    @app.get("/api/me/preferences")
    def preferences(request: Request):
        profile = require_profile(request)
        prefs = profiles.preferences(profile["id"])
        movies = db.get_many(prefs)
        return {"items": [{"movie": movies[mid].as_dict(), **pref}
                          for mid, pref in prefs.items() if mid in movies]}

    @app.put("/api/me/preferences/{movie_id}")
    def save_preference(movie_id: int, body: Preference, request: Request):
        profile = require_profile(request)
        try:
            profiles.save(profile["id"], movie_id, body.rating, body.watchlisted)
        except KeyError:
            raise HTTPException(404, "Movie not found") from None
        return {"rating": body.rating, "watchlisted": body.watchlisted}

    @app.get("/api/me/recommendations")
    def personalized(request: Request, limit: int = Query(10, ge=1, le=50),
                     source: Literal["auto", "tmdb", "demo"] = "auto"):
        profile = require_profile(request)
        model = models.get(source=source)
        return personal_rank(model, profiles.preferences(profile["id"]), limit)

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse((frontend if built_frontend else static) / "index.html")

    @app.get("/api/health")
    def health():
        # Probe the database, not just the HTTP process.
        with db.connection() as conn:
            db.execute(conn, "SELECT 1").fetchone()
        return {"status": "ok"}

    @app.get("/api/genres")
    def genres(source: Literal["auto", "tmdb", "demo"] = "auto"):
        return responses.get(("genres",source), lambda: {"items": db.genres(source)})

    @app.get("/api/catalog")
    def catalog_status():
        counts = db.source_counts()
        return {"counts": counts, "active_source": "tmdb" if counts["tmdb"] else "demo" if counts["demo"] else None}

    @app.get("/api/catalog/feed")
    def catalog_feed(source: Literal["tmdb", "demo"] = "tmdb", limit: int = Query(100, ge=1, le=100),
                     cursor: str | None = Query(None, max_length=200)):
        try:
            return db.feed(source, limit, cursor)
        except StaleCursor as exc:
            raise HTTPException(409, str(exc)) from None
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @app.get("/api/movies")
    def movies(q: str = Query("", max_length=200),
               genre: str = Query("", max_length=100),
               year: int | None = Query(None, ge=1870, le=2200),
               min_rating: float = Query(0, ge=0, le=10),
               sort: Literal["popular", "rating", "newest", "title"] = "popular",
               page: int = Query(1, ge=1, le=10000),
               page_size: int = Query(24, ge=1, le=100),
               source: Literal["auto", "tmdb", "demo"] = "auto"):
        key = (q, genre, year, min_rating, sort, page, page_size, source)
        return responses.get(("search", *key), lambda: db.search(*key))

    @app.get("/api/movies/{movie_id}")
    def movie(movie_id: int):
        result = db.get(movie_id)
        if result is None:
            raise HTTPException(404, "Movie not found")
        return result.as_dict()

    @app.get("/api/movies/{movie_id}/recommendations")
    def recommendations(movie_id: int, limit: int = Query(10, ge=1, le=50)):
        def load():
            model = models.get(movie_id=movie_id)
            if model is None or movie_id not in model.movies:
                raise HTTPException(404, "Movie not found")
            return {"movie_id": movie_id, "method": METHOD,
                    "catalog_size": len(model.movies), "items": model.rank(movie_id, limit)}
        return responses.get(("recommendations", movie_id, limit), load)

    @app.get("/api/semantic-search")
    def search_by_meaning(q: str = Query(..., min_length=1, max_length=500),
                          limit: int = Query(10, ge=1, le=50),
                          source: Literal["auto", "tmdb", "demo"] = "auto"):
        if not q.strip():
            raise HTTPException(422, "Search description cannot be blank")
        movies = list(models.get(source=source).movies.values())
        try:
            matches = semantic_search.search(movies, q, limit)
        except SemanticUnavailable as exc:
            raise HTTPException(503, str(exc)) from None
        return {"query": q.strip(), "method": SEMANTIC_METHOD, "model": MODEL_ID,
                "catalog_size": len(movies), "source": movies[0].source if movies else source,
                "items": matches}

    return app


app = create_app()
