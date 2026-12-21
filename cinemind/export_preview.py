"""Generate the GitHub Pages demo from the very same Python recommendation model.

Only fictional fixture data is allowed in this export. It never opens a
database, reads environment variables, or makes a TMDB request.
"""
from pathlib import Path
import json
import shutil

from .demo import DEMO_MOVIES
from .recommendation import METHOD, Recommender


def export_preview(root: Path) -> None:
    docs = root / "docs"
    assets = docs / "static"
    assets.mkdir(parents=True, exist_ok=True)
    model = Recommender(DEMO_MOVIES)
    data = {
        "source": "fictional_demo",
        "method": METHOD,
        "movies": [movie.as_dict() for movie in DEMO_MOVIES],
        "recommendations": {
            str(movie.id): model.rank(movie.id, 50) for movie in DEMO_MOVIES
        },
    }
    (assets / "catalog.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    for filename in ("app.js", "style.css", "preview.mjs", "semantic.mjs"):
        shutil.copyfile(root / "web" / filename, assets / filename)
    html = (root / "web" / "index.html").read_text(encoding="utf-8")
    html = (html.replace('href="/static/', 'href="./static/')
            .replace('src="/static/', 'src="./static/')
            .replace("<body>", '<body data-catalog="demo">')
            .replace('class="brand" href="/"', 'class="brand" href="./"')
            .replace('<a class="docs" href="/docs">API docs ↗</a>',
                     '<a class="docs" href="https://github.com/Voltrezzz/Cinemind">GitHub ↗</a>')
            .replace("MOVIE CATALOG", "DEMO CATALOG")
            .replace("Explore the imported catalog by title, genre, year and rating.",
                     "Explore six fictional movies and discover related films using Cinemind’s TF-IDF recommendations.")
            .replace('<span>Cinemind · Phase 3</span>',
                     '<span>Cinemind · Phase 3 preview</span>')
            .replace("This product uses the TMDB API but is not endorsed or certified by TMDB.",
                     "Fictional sample data · Recommendations calculated in Python at export time."))
    (docs / "index.html").write_text(html, encoding="utf-8", newline="\n")
    (docs / ".nojekyll").write_text("", encoding="utf-8")


if __name__ == "__main__":
    export_preview(Path(__file__).resolve().parents[1])
    print("GitHub Pages demo exported to docs/")
