"""Bounded, refreshable public TMDB detail metadata; only allowlisted fields persist."""
import json
import re
import time
from math import isfinite

from .tmdb import TMDBError

TTL = 7 * 86400
SCHEMA = """CREATE TABLE IF NOT EXISTS movie_details_v1 (
    movie_id INTEGER PRIMARY KEY REFERENCES movies(id) ON DELETE CASCADE,
    fetched_at BIGINT NOT NULL, payload TEXT NOT NULL)"""


def _entities(rows, limit, predicate=lambda row: True):
    if not isinstance(rows, list):
        raise ValueError("Invalid detail entity list")
    result = {}
    for row in rows:
        if not isinstance(row, dict) or not predicate(row):
            continue
        mid, name = row.get("id"), row.get("name")
        if type(mid) is int and mid > 0 and isinstance(name, str) and name.strip():
            result.setdefault(mid, {"id": mid, "name": name.strip()[:160]})
        if len(result) == limit:
            break
    return list(result.values())


REGIONS = ("IN", "US", "GB", "CA", "AU", "SG", "AE")
OFFERS = ("flatrate", "free", "ads", "rent", "buy")


def trailer_key(videos):
    rows = videos.get("results") if isinstance(videos, dict) else None
    if not isinstance(rows, list):
        return None
    candidates = [v for v in rows if isinstance(v, dict) and v.get("site") == "YouTube"
                  and v.get("type") == "Trailer" and isinstance(v.get("key"), str)
                  and re.fullmatch(r"[A-Za-z0-9_-]{11}", v["key"])]
    if not candidates:
        return None
    best = max(candidates, key=lambda v: (v.get("official") is True,
               "official trailer" in str(v.get("name", "")).lower(), str(v.get("published_at", ""))))
    return best["key"]


def regional_offers(movie_id, payload):
    if not isinstance(payload, dict) or payload.get("id", movie_id) != movie_id:
        return None
    regions = payload.get("results")
    if not isinstance(regions, dict):
        return None
    result = {}
    for region in REGIONS:
        source = regions.get(region)
        if not isinstance(source, dict):
            continue
        groups = {}
        for kind in OFFERS:
            rows = source.get(kind)
            if not isinstance(rows, list):
                continue
            providers = {}
            for row in rows:
                if not isinstance(row, dict):
                    continue
                pid, name, logo = row.get("provider_id"), row.get("provider_name"), row.get("logo_path")
                if type(pid) is not int or pid <= 0 or not isinstance(name, str) or not name.strip():
                    continue
                valid_logo = isinstance(logo, str) and re.fullmatch(r"/[A-Za-z0-9_-]+[.](jpg|png|webp)", logo)
                providers.setdefault(pid, {"id":pid, "name":name.strip()[:100], "logo":logo if valid_logo else None})
            if providers:
                groups[kind] = list(providers.values())
        if groups:
            result[region] = groups
    return result


def normalize_details(movie_id, data):
    if data.get("id") != movie_id or data.get("adult") is True:
        raise ValueError("Unexpected detail movie ID or adult content")
    credits, keywords = data["credits"], data["keywords"]
    runtime = data.get("runtime")
    language = data.get("original_language")
    reviews = []
    # Only public, bounded review previews; do not store account details, avatars,
    # arbitrary URLs or complete reviews. React renders excerpts as text.
    rows = data.get("reviews", {}).get("results", []) if isinstance(data.get("reviews"), dict) else []
    if isinstance(rows, list):
        for row in rows:
            if not isinstance(row, dict): continue
            rid, author, content = row.get("id"), row.get("author"), row.get("content")
            if not all(isinstance(x, str) and x.strip() for x in (rid, author, content)): continue
            rating = row.get("author_details", {}).get("rating") if isinstance(row.get("author_details"), dict) else None
            if type(rating) not in (int, float) or not isfinite(rating) or not 0 <= rating <= 10: rating = None
            date = row.get("created_at")
            excerpt = " ".join(content.split())
            if len(excerpt) > 240: excerpt = excerpt[:237].rsplit(" ", 1)[0] + "…"
            reviews.append({"id":rid[:80],"author":author.strip()[:80],"excerpt":excerpt,"rating":rating,
                            "date":date[:10] if isinstance(date,str) and len(date)>=10 else None})
            if len(reviews) >= 3: break
    return {"runtime": runtime if type(runtime) is int and 0 < runtime <= 1440 else None,
            "original_language": language if isinstance(language, str) and len(language) <= 12 else None,
            "cast": _entities(credits["cast"], 12),
            "directors": _entities(credits["crew"], 6, lambda row: row.get("job") == "Director"),
            "keywords": _entities(keywords["keywords"], 30), "reviews": reviews,
            "trailer": trailer_key(data.get("videos")),
            "providers": regional_offers(movie_id, data.get("watch/providers"))}


def enrich(db, client, movies, budget=700, *, now=None, sleep=time.sleep):
    if not 0 <= budget <= 750:
        raise ValueError("Detail budget must be 0..750")
    now = int(time.time()) if now is None else now
    with db.connection() as conn:
        existing = {mid: (stamp, json.loads(payload)) for mid, stamp, payload in
                    db.execute(conn, "SELECT movie_id, fetched_at, payload FROM movie_details_v1").fetchall()}
    eligible = [m for m in movies if m.source == "tmdb" and m.id > 0]
    # Missing records first, then oldest stale records; popularity breaks ties.
    due = sorted((m for m in eligible if m.id not in existing or not {"reviews", "trailer", "providers"}.issubset(existing[m.id][1]) or now-existing[m.id][0] >= TTL),
                 key=lambda m: (existing.get(m.id, (-1, None))[0], -m.vote_count, m.id))
    stats = {"eligible": len(eligible), "due": len(due), "attempted": 0, "refreshed": 0, "failed": 0}
    streak = 0
    for movie in due[:budget]:
        stats["attempted"] += 1
        try:
            detail = normalize_details(movie.id, client.movie_details(movie.id))
        except (TMDBError, ValueError, KeyError, TypeError, AttributeError):
            stats["failed"] += 1
            streak += 1
            if streak >= 3:
                break
            continue
        streak = 0
        with db.connection() as conn:
            db.execute(conn, """INSERT INTO movie_details_v1(movie_id,fetched_at,payload) VALUES (?,?,?)
                ON CONFLICT(movie_id) DO UPDATE SET fetched_at=excluded.fetched_at,payload=excluded.payload
                WHERE movie_details_v1.fetched_at <= excluded.fetched_at""",
                (movie.id, now, json.dumps(detail, ensure_ascii=False, separators=(",", ":"))))
        existing[movie.id] = (now, detail)
        stats["refreshed"] += 1
        sleep(.10)
    # Publish only current cohort, retaining a stale value if refresh failed.
    result = {m.id: {**existing[m.id][1], "fetched_at": existing[m.id][0]}
              for m in eligible if m.id in existing}
    stats["covered"] = len(result)
    stats["stale"] = sum(now-row["fetched_at"] >= TTL for row in result.values())
    stats["fresh_reused"] = sum(m.id in existing and existing[m.id][0] < now and
                                now-existing[m.id][0] < TTL for m in eligible)
    stats["trailers"] = sum(bool(row.get("trailer")) for row in result.values())
    stats["india_offers"] = sum(bool((row.get("providers") or {}).get("IN")) for row in result.values())
    return result, stats
