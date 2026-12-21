import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlparse, parse_qs

from cinemind.catalog import Catalog
from cinemind.tmdb import TMDBClient, TMDBError


class TMDBTests(unittest.TestCase):
    def test_import_mapping_and_request_contract(self):
        calls = []
        def fake_open(request, timeout):
            parsed = urlparse(request.full_url)
            calls.append((parsed.path, parse_qs(parsed.query)))
            self.assertEqual(request.get_header("Authorization"), "Bearer test-token")
            self.assertEqual(parsed.hostname, "api.themoviedb.org")
            self.assertEqual(timeout, 15)
            if parsed.path.endswith("/genre/movie/list"):
                payload = {"genres": [{"id": 28, "name": "Action"}]}
            else:
                payload = {"results": [{
                    "id": 123, "title": "Fixture Title", "overview": "Fixture plot",
                    "release_date": "2024-01-01", "vote_average": 8.2,
                    "vote_count": 99, "poster_path": "/fixture.jpg", "backdrop_path": "/backdrop.jpg", "genre_ids": [28, 999]
                }], "total_pages": 1}
            return io.BytesIO(json.dumps(payload).encode())

        client = TMDBClient("test-token", opener=fake_open)
        pages = list(client.pages(pages=3, query="two words"))
        self.assertEqual(len(pages), 1)
        self.assertEqual(pages[0][0].genres, ("Action",))
        self.assertEqual(calls[1], ("/3/search/movie", {
            "language": ["en-US"], "include_adult": ["false"], "query": ["two words"], "page": ["1"]
        }))
        with tempfile.TemporaryDirectory() as tmp:
            db = Catalog("sqlite:///" + str(Path(tmp) / "movie.db"))
            db.init()
            db.upsert(pages[0])
            db.upsert(pages[0])
            saved = db.search(q="fixture", genre="Action")["items"]
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0]["poster_url"], "https://image.tmdb.org/t/p/w500/fixture.jpg")
            self.assertEqual(saved[0]["backdrop_url"], "https://image.tmdb.org/t/p/w1280/backdrop.jpg")
            self.assertEqual(saved[0]["release_year"], 2024)

    def test_no_token(self):
        with self.assertRaises(TMDBError):
            TMDBClient("")

    def test_http_failure_is_sanitized(self):
        def denied(request, timeout):
            raise HTTPError(request.full_url, 401, "Unauthorized", {}, None)
        with self.assertRaises(TMDBError) as result:
            TMDBClient("private-value", opener=denied).genre_map()
        self.assertNotIn("private-value", str(result.exception))
        self.assertIn("401", str(result.exception))

    def test_missing_optional_values(self):
        movie = TMDBClient.normalize({"id": 12, "title": "Missing values"}, {})
        self.assertIsNone(movie.release_year)
        self.assertIsNone(movie.poster_url)
        self.assertEqual(movie.rating, 0)

    def test_untrusted_image_path_is_not_a_url(self):
        movie = TMDBClient.normalize({"id": 9, "title": "Fixture", "poster_path": "//other.example/a.jpg",
                                      "backdrop_path": '/bad.jpg"),url(https://other.example/a.jpg)'}, {})
        self.assertIsNone(movie.poster_url)
        self.assertIsNone(movie.as_dict()["backdrop_url"])


if __name__ == "__main__":
    unittest.main()
