import argparse

from .catalog import Catalog
from .config import Settings
from .demo import DEMO_MOVIES
from .tmdb import TMDBClient, TMDBError


def main():
    parser = argparse.ArgumentParser(description="Cinemind catalog management")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Create catalog tables")
    commands.add_parser("seed-demo", help="Insert fictional demo records")
    importer = commands.add_parser("import-tmdb", help="Import TMDB movie metadata")
    importer.add_argument("--pages", type=int, choices=range(1, 51), default=1, metavar="1..50")
    importer.add_argument("--query", default="", help="Import titles matching a TMDB search")
    args = parser.parse_args()
    settings = Settings.from_env()
    catalog = Catalog(settings.database_url)
    catalog.init()
    if args.command == "init":
        print("Catalog initialized.")
    elif args.command == "seed-demo":
        print(f"Upserted {catalog.upsert(DEMO_MOVIES)} fictional demo movies.")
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
