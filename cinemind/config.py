import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str
    tmdb_access_token: str = field(repr=False)
    secure_cookies: bool = False
    public_origin: str = ""

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> "Settings":
        # Read only supported settings from a local, ignored .env file. Shell
        # environment variables take precedence (including intentionally empty ones).
        local = {}
        path = env_file if env_file is not None else Path(__file__).resolve().parents[1] / ".env"
        if path.is_file():
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                key, sep, value = line.strip().partition("=")
                if sep and key.strip() in {"DATABASE_URL", "TMDB_ACCESS_TOKEN", "CINEMIND_SECURE_COOKIES", "CINEMIND_PUBLIC_ORIGIN"}:
                    value = value.strip()
                    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                        value = value[1:-1]
                    local[key.strip()] = value
        return cls(
            database_url=os.getenv("DATABASE_URL", local.get("DATABASE_URL", "sqlite:///data/cinemind.db")),
            tmdb_access_token=os.getenv("TMDB_ACCESS_TOKEN", local.get("TMDB_ACCESS_TOKEN", "")).strip(),
            secure_cookies=os.getenv("CINEMIND_SECURE_COOKIES", local.get("CINEMIND_SECURE_COOKIES", "false")).strip().lower() in {"1", "true", "yes"},
            public_origin=os.getenv("CINEMIND_PUBLIC_ORIGIN",local.get("CINEMIND_PUBLIC_ORIGIN","")).strip(),
        )
