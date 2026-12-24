"""Build a public movie-metadata snapshot directly from TMDB in a trusted job.

Only provider movie metadata and fitted sparse vectors are exported. The access
token, private databases, profile records, and sessions are never serialized.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile

from .catalog import Catalog
from .config import Settings
from .recommendation import METHOD, Recommender
from .tmdb import TMDBClient, TMDBError


def snapshot(movies):
    if not movies or any(m.source != "tmdb" or m.id <= 0 for m in movies):
        raise ValueError("A public TMDB snapshot must contain only real movie records.")
    model = Recommender(movies)
    return {"source": "tmdb", "method": METHOD,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "movies": [movie.as_dict() for movie in movies],
            "vectors": model.vectors}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pages", type=int, choices=range(1, 51), default=10)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        client = TMDBClient(Settings.from_env().tmdb_access_token)
        with tempfile.TemporaryDirectory() as tmp:
            db = Catalog("sqlite:///" + str(Path(tmp) / "public_catalog.db"))
            db.init()
            # Include top-rated classics and regional cinema alongside popular
            # releases. All records come from the provider, never fixtures.
            for pages, options in [(args.pages, {}), (5, {"sort_by": "vote_average.desc"}),
                                   (5, {"original_language": "ta"}), (5, {"original_language": "hi"})]:
                for movies in client.pages(pages, **options):
                    db.upsert(movies)
            data = snapshot(db.semantic_movies("tmdb"))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"Exported {len(data['movies'])} verified TMDB records; no private data included.")
    except (TMDBError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
