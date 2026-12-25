"""Append-only schema migrations, transaction-bound ledger and startup serialization."""
from dataclasses import dataclass
from hashlib import sha256
import json
import time


@dataclass(frozen=True)
class Migration:
    namespace: str
    version: int
    statements: tuple[str,...]
    legacy_backdrop: bool = False

    @property
    def checksum(self):
        return sha256(json.dumps([self.namespace,self.version,self.statements,self.legacy_backdrop],separators=(",",":"),ensure_ascii=False).encode()).hexdigest()


LEDGER="""CREATE TABLE IF NOT EXISTS schema_migrations (
    namespace TEXT NOT NULL, version INTEGER NOT NULL CHECK(version > 0),
    checksum TEXT NOT NULL, applied_at BIGINT NOT NULL,
    PRIMARY KEY(namespace,version))"""


def migration_plan(public_only=False):
    # These SQL constants are historical definitions. Append a new migration
    # for changes; never edit an already-applied migration's SQL.
    from .catalog import SCHEMA
    from .profiles import SCHEMA as ACCOUNT_SCHEMA
    from .ingestion import SCHEMA as INGESTION_SCHEMA
    from .enrichment import SCHEMA as ENRICHMENT_SCHEMA
    plan=(Migration("catalog",1,(*SCHEMA,"INSERT INTO catalog_revision(id,revision) VALUES (1,0) ON CONFLICT(id) DO NOTHING")),
          Migration("catalog",2,(),legacy_backdrop=True),
          Migration("catalog",3,(*INGESTION_SCHEMA,ENRICHMENT_SCHEMA)))
    from .profiles import SOCIAL_SCHEMA
    return plan if public_only else (*plan,Migration("account",1,ACCOUNT_SCHEMA),Migration("account",2,SOCIAL_SCHEMA))


def apply_plan(db, conn, plan):
    db.execute(conn,LEDGER)
    known={(m.namespace,m.version):m for m in plan}
    applied={(r[0],r[1]):r[2] for r in db.execute(conn,"SELECT namespace,version,checksum FROM schema_migrations").fetchall()}
    for key,checksum in applied.items():
        if key not in known or known[key].checksum!=checksum:
            raise ValueError("Unsupported or modified schema migration; refusing to continue")
    for namespace in {m.namespace for m in plan}:
        versions=sorted(v for name,v in applied if name==namespace)
        if versions!=list(range(1,len(versions)+1)):raise ValueError("Schema migration ledger has a gap")
    changed=[]
    for migration in plan:
        key=(migration.namespace,migration.version)
        if key in applied:continue
        for statement in migration.statements:db.execute(conn,statement)
        if migration.legacy_backdrop:
            if db.postgres:db.execute(conn,"ALTER TABLE movies ADD COLUMN IF NOT EXISTS backdrop_path TEXT")
            elif "backdrop_path" not in {row[1] for row in db.execute(conn,"PRAGMA table_info(movies)")}:
                db.execute(conn,"ALTER TABLE movies ADD COLUMN backdrop_path TEXT")
        db.execute(conn,"INSERT INTO schema_migrations(namespace,version,checksum,applied_at) VALUES (?,?,?,?)",
                   (*key,migration.checksum,int(time.time())))
        changed.append(f"{key[0]}:{key[1]}")
    return changed


def migrate(db,*,public_only=False):
    if public_only and db.postgres:raise ValueError("Public checkpoint storage must be a dedicated SQLite database")
    with db.connection() as conn:
        # DB-wide migration lock before reading the ledger, including first boot.
        if db.postgres:db.execute(conn,"SELECT pg_advisory_xact_lock(724064319)").fetchone()
        else:db.execute(conn,"BEGIN IMMEDIATE")
        if public_only:
            tables={r[0] for r in db.execute(conn,"SELECT name FROM sqlite_master WHERE type='table'")}
            if tables & {"profiles","sessions","preferences","friendships","film_suggestions","preferences_v1_legacy"}:raise ValueError("Refusing to use an account database as a public checkpoint")
        return apply_plan(db,conn,migration_plan(public_only))
