"""Persistent hosted account service seeded from Cinemind's validated public release.

Only public movie metadata is imported. Profiles, sessions, preferences and
friend connections stay in the configured private PostgreSQL database.
"""
from dataclasses import dataclass, replace
import json
import math
import os
from urllib.request import Request, urlopen
from urllib.error import URLError

from .catalog import Catalog
from .config import Settings
from .models import Movie, image_url
from .provenance import verify_manifest
from .enrichment import normalize_details


RELEASE_ROOT = "https://voltrezzz.github.io/Cinemind/"
MAX_CATALOG = 12 * 1024 * 1024


@dataclass(frozen=True)
class PublicRelease:
    catalog: bytes
    license: bytes
    release_id: str
    movies: list[Movie]
    details: list[tuple[int, int, dict]]


def fetch_public(filename, maximum):
    """Fixed, public HTTPS sources; never forward private credentials."""
    if filename not in {"catalog.json", "release-manifest.json", "movielens-license.txt"}:
        raise ValueError("Unexpected public release file")
    url=RELEASE_ROOT+filename
    with urlopen(Request(url,headers={"User-Agent":"Cinemind-Hosted/1.0"}),timeout=12) as response:
        if response.geturl()!=url:raise ValueError("Unexpected release redirect")
        raw=response.read(maximum+1)
    if not raw or len(raw)>maximum:raise ValueError("Public release size exceeds limit")
    return raw


def _image_path(url, size):
    if url is None:return None
    prefix=f"https://image.tmdb.org/t/p/{size}"
    if not isinstance(url,str) or not url.startswith(prefix):raise ValueError("Unexpected provider image")
    path=url[len(prefix):]
    if image_url(path,size)!=url:raise ValueError("Invalid image path")
    return path


def decode_release(raw, manifest_raw, license_raw):
    manifest=json.loads(manifest_raw)
    verify_manifest(manifest,raw,license_raw)
    data=json.loads(raw)
    movies=[];details=[]
    for row in data['movies']:
        mid,title,overview,year,rating,votes,genres=(row[k] for k in ('id','title','overview','release_year','rating','vote_count','genres'))
        if (type(mid) is not int or not 0<mid<=2147483647 or row['source']!='tmdb'
            or not isinstance(title,str) or not title.strip() or len(title)>1000
            or not isinstance(overview,str) or len(overview)>20000
            or (year is not None and (type(year) is not int or not 1870<=year<=2200))
            or type(rating) not in (int,float) or not math.isfinite(rating) or not 0<=rating<=10
            or type(votes) is not int or not 0<=votes<=2147483647
            or not isinstance(genres,list) or len(genres)>40
            or any(not isinstance(g,str) or not g.strip() or len(g)>120 for g in genres)):
            raise ValueError('Invalid public movie metadata')
        movies.append(Movie(mid,title,overview,year,float(rating),votes,_image_path(row.get('poster_url'),'w500'),tuple(genres),'tmdb',_image_path(row.get('backdrop_url'),'w1280')))
        detail=row.get('details')
        if detail is not None:
            stamp=detail['fetched_at']
            if type(stamp) is not int or not 0<=stamp<2**63:raise ValueError('Invalid public detail timestamp')
            payload=normalize_details(mid,{'id':mid,'runtime':detail.get('runtime'),'original_language':detail.get('original_language'),
                'credits':{'cast':detail['cast'],'crew':[{**person,'job':'Director'} for person in detail['directors']]},
                'keywords':{'keywords':detail['keywords']}})
            details.append((mid,stamp,payload))
    return PublicRelease(raw,license_raw,manifest['release_id'],movies,details)


def load_release(fetch=fetch_public):
    manifest=fetch('release-manifest.json',128*1024)
    raw=fetch('catalog.json',MAX_CATALOG)
    license_raw=fetch('movielens-license.txt',128*1024)
    return decode_release(raw,manifest,license_raw)


def import_release(db,release):
    # Repeatable bootstrap: preserve all account data and any previously saved
    # movie IDs, even when that movie isn't in the latest public cohort.
    with db.connection() as conn:
        db.lock_catalog(conn)
        stats=db.apply_movies(conn,release.movies)
        for mid,stamp,payload in release.details:
            db.execute(conn,"""INSERT INTO movie_details_v1(movie_id,fetched_at,payload) VALUES (?,?,?)
                ON CONFLICT(movie_id) DO UPDATE SET fetched_at=excluded.fetched_at,payload=excluded.payload
                WHERE movie_details_v1.fetched_at<=excluded.fetched_at""",(mid,stamp,json.dumps(payload,ensure_ascii=False,separators=(',',':'))))
    return stats


def main():
    from uvicorn import run
    from .api import create_app
    # Render supplies its own trusted deployment origin. Other hosts explicitly
    # configure CINEMIND_PUBLIC_ORIGIN. Never infer from forwarded request fields.
    settings=Settings.from_env()
    origin=settings.public_origin or os.getenv('RENDER_EXTERNAL_URL','')
    if not settings.database_url.startswith('postgresql://') or not origin.startswith('https://'):
        raise SystemExit('Hosted mode requires persistent PostgreSQL and an HTTPS public origin')
    settings=replace(settings,secure_cookies=True,public_origin=origin)
    db=Catalog(settings.database_url)
    db.init()
    release=None
    try:
        loaded=load_release()
        stats=import_release(db,loaded)
        release=loaded
        print('Verified public release '+release.release_id+'; '+json.dumps(stats),flush=True)
    except (OSError,URLError,ValueError,TypeError,KeyError,AttributeError):
        # A failed transfer must never wipe preferences or replace valid data.
        if not db.source_counts()['tmdb']:raise SystemExit('No verified real catalog available; retry after Pages refresh') from None
        print('Public release could not be verified; using existing real database catalog',flush=True)
    run(create_app(db,settings=settings,public_release=release),host='0.0.0.0',port=int(os.getenv('PORT','8000')),proxy_headers=False)


if __name__=='__main__':main()
