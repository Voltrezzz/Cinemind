from dataclasses import dataclass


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

    @property
    def poster_url(self) -> str | None:
        # Only build URLs on the known image host, never use arbitrary URLs.
        if self.poster_path and self.poster_path.startswith("/"):
            return "https://image.tmdb.org/t/p/w500" + self.poster_path
        return None

    def as_dict(self) -> dict:
        return {
            "id": self.id, "title": self.title, "overview": self.overview,
            "release_year": self.release_year, "rating": self.rating,
            "vote_count": self.vote_count, "poster_url": self.poster_url,
            "genres": list(self.genres), "source": self.source,
        }
