import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    tmdb_access_token: str

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.getenv("DATABASE_URL", "sqlite:///data/cinemind.db"),
            tmdb_access_token=os.getenv("TMDB_ACCESS_TOKEN", "").strip(),
        )
