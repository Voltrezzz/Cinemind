"""TMDB v3 metadata importer; never sends credentials to the browser."""
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .models import Movie


class TMDBError(RuntimeError):
    pass


class TMDBClient:
    base_url = "https://api.themoviedb.org/3"

    def __init__(self, token: str, opener=urlopen):
        if not token:
            raise TMDBError("Set TMDB_ACCESS_TOKEN to your TMDB API Read Access Token.")
        self.token = token
        self.opener = opener

    def _get(self, path: str, params: dict) -> dict:
        req = Request(self.base_url + path + "?" + urlencode(params),
                      headers={"Authorization": "Bearer " + self.token,
                               "Accept": "application/json", "User-Agent": "Cinemind/0.1"})
        try:
            with self.opener(req, timeout=15) as response:
                return json.load(response)
        except HTTPError as exc:
            raise TMDBError(f"TMDB returned HTTP {exc.code}. Check the token or retry later.") from None
        except (URLError, TimeoutError, OSError, ValueError):
            raise TMDBError("Could not retrieve valid TMDB data. Check your connection.") from None

    def genre_map(self) -> dict[int, str]:
        return {item["id"]: item["name"]
                for item in self._get("/genre/movie/list", {"language": "en-US"})["genres"]}

    @staticmethod
    def normalize(item: dict, genres: dict[int, str]) -> Movie:
        date = str(item.get("release_date") or "")
        year = int(date[:4]) if len(date) >= 4 and date[:4].isdigit() else None
        return Movie(
            id=int(item["id"]), title=item["title"],
            overview=item.get("overview") or "", release_year=year,
            rating=float(item.get("vote_average") or 0),
            vote_count=int(item.get("vote_count") or 0),
            poster_path=item.get("poster_path"),
            genres=tuple(genres[g] for g in item.get("genre_ids", []) if g in genres),
            backdrop_path=item.get("backdrop_path"),
        )

    def pages(self, pages: int = 1, query: str = "", *, sort_by: str = "popularity.desc", original_language: str = ""):
        if not 1 <= pages <= 50:
            raise ValueError("Import 1 to 50 pages at a time.")
        genres = self.genre_map()
        path = "/search/movie" if query else "/discover/movie"
        params = {"language": "en-US", "include_adult": "false"}
        params.update({"query": query} if query else {"sort_by": sort_by})
        if not query and original_language:
            params["with_original_language"] = original_language
        if not query and sort_by == "vote_average.desc":
            params["vote_count.gte"] = 500
        for page in range(1, pages + 1):
            data = self._get(path, {**params, "page": page})
            yield [self.normalize(item, genres) for item in data["results"]]
            if page >= data.get("total_pages", page):
                break
