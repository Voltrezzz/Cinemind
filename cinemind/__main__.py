import argparse
import json

from .catalog import Catalog
from .config import Settings
from .demo import DEMO_MOVIES
from .ingestion import CheckpointConflict, Feed, public_feeds, scan
from .tmdb import TMDBClient, TMDBError


def main():
    parser = argparse.ArgumentParser(description="Cinemind catalog management")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Create catalog tables")
    commands.add_parser("migrate", help="Apply pending checked schema migrations")
    commands.add_parser("seed-demo", help="Insert fictional demo records")
    importer = commands.add_parser("import-tmdb", help="Import TMDB movie metadata")
    importer.add_argument("--pages", type=int, choices=range(1, 51), default=1, metavar="1..50")
    importer.add_argument("--query", default="", help="Import titles matching a TMDB search")
    sync = commands.add_parser("sync-tmdb", help="Resume a checkpointed, delta-writing TMDB scan")
    sync.add_argument("--pages", type=int, choices=range(1, 51), default=20, metavar="1..50")
    sync.add_argument("--query", default="", help="Scan a single title-search feed instead")
    sync.add_argument("--page-budget", type=int, choices=range(1, 201), default=50, metavar="1..200")
    sync.add_argument("--resume", action="store_true", help="Reuse a completed checkpoint instead of starting a new cycle")
    args = parser.parse_args()
    settings = Settings.from_env()
    catalog = Catalog(settings.database_url)
    applied = catalog.init()
    if args.command == "init":
        print("Catalog initialized.")
    elif args.command == "migrate":
        print(json.dumps({"applied":applied,"status":"current"}))
    elif args.command == "seed-demo":
        print(f"Upserted {catalog.upsert(DEMO_MOVIES)} fictional demo movies.")
    elif args.command == "sync-tmdb":
        try:
            client = TMDBClient(settings.tmdb_access_token)
            feeds = (Feed(args.pages, args.query.strip()),) if args.query.strip() else public_feeds(args.pages)
            cursor, report = scan(catalog, client, feeds, budget=args.page_budget, new_cycle=not args.resume)
            print("TMDB ingestion " + json.dumps(report, sort_keys=True))
            print("Scan complete." if cursor.completed else "Checkpoint saved. Rerun with the same feed settings to resume.")
        except (TMDBError, CheckpointConflict, ValueError) as exc:
            parser.exit(1, f"{exc}\n")
    else:
        try:
            client = TMDBClient(settings.tmdb_access_token)
            count = 0
            for movies in client.pages(args.pages, args.query.strip()):
                count += catalog.upsert(movies)
                print(f"Records upserted so far: {count}")
            print("Import complete.")
        except TMDBError as exc:
            parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
