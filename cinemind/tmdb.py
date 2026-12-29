"""TMDB v3 metadata importer; never sends credentials to the browser."""
import json
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from math import isfinite
import random
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .models import Movie


class TMDBError(RuntimeError):
    pass


class TMDBClient:
    base_url = "https://api.themoviedb.org/3"

    def __init__(self, token: str, opener=urlopen, *, sleep=time.sleep, jitter=random.random, attempts=4):
        if not token:
            raise TMDBError("Set TMDB_ACCESS_TOKEN to your TMDB API Read Access Token.")
        if not 1 <= attempts <= 5:
            raise ValueError("Use 1 to 5 request attempts")
        self.token = token
        self.opener = opener
        self.sleep = sleep
        self.jitter = jitter
        self.attempts = attempts
        self.requests = 0
        self.retries = 0

    @staticmethod
    def _retry_after(headers):
        value = headers.get("Retry-After") if headers else None
        if not value:
            return 0.0
        try:
            seconds = float(value)
        except (TypeError, ValueError):
            try:
                seconds = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
            except (TypeError, ValueError, OverflowError):
                return 0.0
        return max(0.0, seconds) if isfinite(seconds) else 0.0

    def _get(self, path: str, params: dict) -> dict:
        req = Request(self.base_url + path + "?" + urlencode(params),
                      headers={"Authorization": "Bearer " + self.token,
                               "Accept": "application/json", "User-Agent": "Cinemind/0.1"})
        for attempt in range(self.attempts):
            retry_after = 0.0
            self.requests += 1
            try:
                with self.opener(req, timeout=15) as response:
                    payload = json.load(response)
                    if not isinstance(payload, dict):
                        raise ValueError("Expected a JSON object")
                    return payload
            except HTTPError as exc:
                message = f"TMDB returned HTTP {exc.code}. Check the token or retry later."
                retry_after = self._retry_after(exc.headers)
                exc.close()
                if exc.code not in {408, 429, 500, 502, 503, 504}:
                    raise TMDBError(message) from None
            except (URLError, TimeoutError, OSError, ValueError):
                message = "Could not retrieve valid TMDB data. Check your connection."
            if attempt + 1 == self.attempts or retry_after > 60:
                raise TMDBError(message) from None
            self.retries += 1
            # If provider asks for a longer wait, fail instead of ignoring it.
            self.sleep(max(retry_after, min(60, 2 ** attempt + self.jitter())))

    def genre_map(self) -> dict[int, str]:
        try:
            genres = self._get("/genre/movie/list", {"language": "en-US"})["genres"]
            if not isinstance(genres, list) or not genres:
                raise ValueError("Missing genres")
            result = {int(item["id"]): item["name"] for item in genres}
            if any(not isinstance(name, str) or not name.strip() for name in result.values()):
                raise ValueError("Invalid genre name")
            return result
        except (KeyError, TypeError, ValueError):
            raise TMDBError("TMDB returned an invalid genre list.") from None

    def movie_details(self, movie_id: int):
        if type(movie_id) is not int or movie_id <= 0:
            raise ValueError("Invalid TMDB movie ID")
        data = self._get(f"/movie/{movie_id}", {"language": "en-US",
            "append_to_response": "credits,keywords,reviews,videos,watch/providers"})
        # Some TMDB responses omit nested append paths. Use the dedicated
        # endpoint in that case without losing the rest of the film details.
        if "watch/providers" not in data:
            try:
                data["watch/providers"] = self._get(f"/movie/{movie_id}/watch/providers", {})
            except TMDBError:
                pass
        return data

    @staticmethod
    def normalize(item: dict, genres: dict[int, str]) -> Movie:
        if not isinstance(item, dict) or type(item.get("id")) is not int or item["id"] <= 0:
            raise ValueError("Invalid movie ID")
        if not isinstance(item.get("title"), str) or not item["title"].strip():
            raise ValueError("Invalid movie title")
        date = str(item.get("release_date") or "")
        year = int(date[:4]) if len(date) >= 4 and date[:4].isdigit() else None
        rating, votes = float(item.get("vote_average") or 0), int(item.get("vote_count") or 0)
        if not isfinite(rating) or not 0 <= rating <= 10 or votes < 0:
            raise ValueError("Invalid rating or vote count")
        if item.get("overview") is not None and not isinstance(item["overview"], str):
            raise ValueError("Invalid overview")
        if any(item.get(k) is not None and not isinstance(item[k], str) for k in ("poster_path", "backdrop_path")):
            raise ValueError("Invalid image path")
        return Movie(
            id=int(item["id"]), title=item["title"],
            overview=item.get("overview") or "", release_year=year,
            rating=rating, vote_count=votes,
            poster_path=item.get("poster_path"),
            genres=tuple(genres[g] for g in item.get("genre_ids", []) if g in genres),
            backdrop_path=item.get("backdrop_path"),
        )

    def fetch_page(self, page: int, genres: dict[int, str], query: str = "", *,
                   sort_by: str = "popularity.desc", original_language: str = ""):
        if not 1 <= page <= 50:
            raise ValueError("Import pages 1 through 50")
        path = "/search/movie" if query else "/discover/movie"
        params = {"language": "en-US", "include_adult": "false"}
        params.update({"query": query} if query else {"sort_by": sort_by})
        if not query and original_language:
            params["with_original_language"] = original_language
        if not query and sort_by == "vote_average.desc":
            params["vote_count.gte"] = 500
        data = self._get(path, {**params, "page": page})
        try:
            results, total = data["results"], data["total_pages"]
            if not isinstance(results, list) or type(total) is not int or total < 0:
                raise ValueError("Invalid page metadata")
            if "page" in data and data["page"] != page:
                raise ValueError("Unexpected page")
            if results and total < page:
                raise ValueError("Inconsistent page metadata")
            movies = [self.normalize(item, genres) for item in results if item.get("adult") is not True]
            return movies, total
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            raise TMDBError("TMDB returned an invalid movie page; checkpoint not advanced.") from None

    def pages(self, pages: int = 1, query: str = "", *, sort_by: str = "popularity.desc", original_language: str = ""):
        if not 1 <= pages <= 50:
            raise ValueError("Import 1 to 50 pages at a time.")
        genres = self.genre_map()
        for page in range(1, pages + 1):
            movies, total = self.fetch_page(page, genres, query, sort_by=sort_by, original_language=original_language)
            yield movies
            if page >= total:
                break
