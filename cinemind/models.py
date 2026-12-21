from dataclasses import dataclass
import re


def image_url(path: str | None, size: str) -> str | None:
    # Provider image paths are a single filename, not arbitrary URLs or CSS.
    if path and re.fullmatch(r"/[A-Za-z0-9_-]+\.[A-Za-z0-9]+", path):
        return f"https://image.tmdb.org/t/p/{size}{path}"
    return None


@dataclass(frozen=True)
class Movie:
    id: int
    title: str
    overview: str
    release_year: int | None
    rating: float
    vote_count: int
    poster_path: str | None
    genres: tuple[str, ...]
    source: str = "tmdb"
    backdrop_path: str | None = None

    @property
    def poster_url(self) -> str | None:
        # Only build URLs on the known image host, never use arbitrary URLs.
        return image_url(self.poster_path, "w500")

    def as_dict(self) -> dict:
        return {
            "id": self.id, "title": self.title, "overview": self.overview,
            "release_year": self.release_year, "rating": self.rating,
            "vote_count": self.vote_count, "poster_url": self.poster_url,
            "genres": list(self.genres), "source": self.source,
            "backdrop_url": image_url(self.backdrop_path, "w1280"),
        }
