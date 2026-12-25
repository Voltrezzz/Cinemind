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
from .ingestion import CheckpointConflict, IngestionStore, public_feeds, scan
from .enrichment import enrich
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
    parser.add_argument("--state-db", type=Path, help="Dedicated public-metadata SQLite checkpoint database")
    parser.add_argument("--page-budget", type=int, choices=range(1, 201), default=100, metavar="1..200")
    parser.add_argument("--checkpoint-only", action="store_true", help="Commit progress without publishing")
    parser.add_argument("--resume", action="store_true", help="Resume existing cycle; reuse it if complete")
    parser.add_argument("--detail-budget", type=int, choices=range(0, 751), default=0, metavar="0..750")
    args = parser.parse_args()
    if (args.checkpoint_only or args.resume) and args.state_db is None:
        parser.error("--checkpoint-only and --resume require --state-db")

    def export(path):
        db = Catalog("sqlite:///" + str(path))
        db.init(public_only=True)
        client = TMDBClient(Settings.from_env().tmdb_access_token)
        cursor, report = scan(db, client, public_feeds(args.pages), budget=args.page_budget, new_cycle=not args.resume)
        print("TMDB ingestion " + json.dumps(report, sort_keys=True))
        if args.checkpoint_only:
            return
        if not cursor.completed:
            raise ValueError("Catalog scan is incomplete; rerun with --resume. No snapshot was published.")
        movies = IngestionStore(db).cohort(cursor)
        data = snapshot(movies)
        if args.detail_budget:
            details, detail_report = enrich(db, client, movies, args.detail_budget)
            for movie in data["movies"]:
                if movie["id"] in details:
                    movie["details"] = details[movie["id"]]
            data["enrichment"] = detail_report
            print("TMDB detail enrichment " + json.dumps(detail_report, sort_keys=True))
        data["updated_at"] = datetime.fromtimestamp(cursor.updated_at, timezone.utc).isoformat()
        data["ingestion"] = {"method": "checkpointed-discovery-delta-v1", "completed": True,
                             **{key: report[key] for key in ("generation", "pages", "received", "inserted", "updated", "unchanged", "duplicates")}}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        # Replace only after a complete, serializable snapshot has been written.
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        temporary.replace(args.output)
        print(f"Exported {len(data['movies'])} verified TMDB records; no private data included.")

    try:
        if args.state_db is not None:
            export(args.state_db)
        else:
            with tempfile.TemporaryDirectory() as tmp:
                export(Path(tmp) / "public_catalog.db")
    except (TMDBError, CheckpointConflict, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
