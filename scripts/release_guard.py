"""Fail closed on unintended public artifact files or private SQLite cache tables."""
import argparse
import json
import os
from pathlib import Path
import re
import sqlite3

from cinemind.provenance import verify_manifest
from scripts.supabase_config import validate_config

ROOT_FILES={"index.html","catalog.json","movielens-license.txt","release-manifest.json",".nojekyll","supabase-config.json"}
TABLES={"movies","movie_genres","catalog_revision","ingestion_state","ingestion_members","movie_details_v1","schema_migrations"}
CATALOG_FIELDS={"source","method","updated_at","movies","vectors","ingestion","enrichment","collaborative","matrix","hybrid","learning_to_rank"}
PRIVATE_KEYS={"password","password_hash","tmdb_access_token","access_token","refresh_token","session_token","token_hash","profile_id","user_id","userid","cookie","authorization"}


def has_private_key(value):
    if isinstance(value,dict):return any(key.lower() in PRIVATE_KEYS or has_private_key(item) for key,item in value.items())
    if isinstance(value,list):return any(has_private_key(item) for item in value)
    return False


def verify_artifacts(root, secret=""):
    root=root.resolve();seen=set();total=0;secret=secret.encode() if secret else b""
    if not root.is_dir():raise ValueError("Missing release directory")
    for path in root.rglob("*"):
        relative=path.relative_to(root).as_posix()
        if path.is_symlink():raise ValueError("Release must not contain symbolic links")
        if path.is_dir():
            if relative!="assets":raise ValueError("Unexpected release directory")
            continue
        if relative not in ROOT_FILES and not re.fullmatch(r"assets/[A-Za-z0-9_.-]+\.(js|css)",relative):
            raise ValueError("Unexpected release file")
        if path.stat().st_size>50*1024*1024:raise ValueError("Release file exceeds size bound")
        raw=path.read_bytes()
        if secret and secret in raw:raise ValueError("Credential detected in release; content withheld")
        if relative=="supabase-config.json":validate_config(json.loads(raw))
        seen.add(relative);total+=len(raw)
    if not {"index.html","catalog.json","movielens-license.txt","release-manifest.json"}<=seen or not any(p.endswith('.js') for p in seen):raise ValueError("Incomplete release artifact")
    raw=(root/"catalog.json").read_bytes();catalog=json.loads(raw)
    if set(catalog)!=CATALOG_FIELDS or has_private_key(catalog):raise ValueError("Unexpected or private catalog fields")
    verify_manifest(json.loads((root/"release-manifest.json").read_bytes()),raw,(root/"movielens-license.txt").read_bytes())
    return {"files":len(seen),"bytes":total,"credential_checked":bool(secret),"manifest_verified":True}


def verify_checkpoint(path):
    conn=sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        objects=conn.execute("SELECT type,name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()
        tables={name for kind,name in objects if kind=='table'}
        if tables!=TABLES or any(kind not in {'table','index'} for kind,_ in objects):raise ValueError("Checkpoint contains unexpected schema objects")
        if conn.execute("SELECT COUNT(*) FROM movies WHERE source!='tmdb' OR id<=0").fetchone()[0]:raise ValueError("Checkpoint has non-public movie sources")
        if conn.execute("SELECT COUNT(*) FROM schema_migrations WHERE namespace!='catalog'").fetchone()[0]:raise ValueError("Checkpoint contains account migrations")
        if conn.execute("PRAGMA quick_check").fetchone()[0]!='ok' or conn.execute("PRAGMA foreign_key_check").fetchone() is not None:raise ValueError("Checkpoint integrity check failed")
        return {"tables":len(tables),"catalog_only":True,"integrity":"ok"}
    finally:conn.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--release",type=Path,required=True);parser.add_argument("--checkpoint",type=Path,required=True)
    args=parser.parse_args();secret=os.getenv("TMDB_ACCESS_TOKEN","")
    if not secret:parser.error("Private TMDB token required for exact-match artifact check")
    try:report={"artifact":verify_artifacts(args.release,secret),"checkpoint":verify_checkpoint(args.checkpoint)}
    except (ValueError,KeyError,TypeError,OSError,sqlite3.Error) as exc:parser.exit(1,f"Public release guard rejected artifact ({type(exc).__name__}); contents withheld\n")
    print("Release security guard "+json.dumps(report,sort_keys=True))
