"""HTTP entry point. Run with: uv run uvicorn cinemind.api:app --reload."""
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .catalog import Catalog
from .config import Settings


def create_app(catalog: Catalog | None = None) -> FastAPI:
    db = catalog or Catalog(Settings.from_env().database_url)

    @asynccontextmanager
    async def lifespan(app):
        db.init()
        yield

    app = FastAPI(title="Cinemind Catalog API", version="0.1.0", lifespan=lifespan)
    static = Path(__file__).resolve().parents[1] / "web"
    app.mount("/static", StaticFiles(directory=static), name="static")

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(static / "index.html")

    @app.get("/api/health")
    def health():
        # Probe the database, not just the HTTP process.
        with db.connection() as conn:
            db.execute(conn, "SELECT 1").fetchone()
        return {"status": "ok"}

    @app.get("/api/genres")
    def genres():
        return {"items": db.genres()}

    @app.get("/api/movies")
    def movies(q: str = Query("", max_length=200),
               genre: str = Query("", max_length=100),
               year: int | None = Query(None, ge=1870, le=2200),
               min_rating: float = Query(0, ge=0, le=10),
               sort: Literal["popular", "rating", "newest", "title"] = "popular",
               page: int = Query(1, ge=1, le=10000),
               page_size: int = Query(24, ge=1, le=100)):
        return db.search(q, genre, year, min_rating, sort, page, page_size)

    @app.get("/api/movies/{movie_id}")
    def movie(movie_id: int):
        result = db.get(movie_id)
        if result is None:
            raise HTTPException(404, "Movie not found")
        return result.as_dict()

    return app


app = create_app()
