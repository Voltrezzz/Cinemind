"""Account, session and preference persistence for the full application."""
import hashlib
import hmac
import re
import secrets
import time

SESSION_SECONDS = 7 * 24 * 60 * 60
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS profiles (
        id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE,
        salt TEXT NOT NULL, password_hash TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS sessions (
        token_hash TEXT PRIMARY KEY, profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        expires_at BIGINT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS preferences (
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        movie_id INTEGER NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
        rating INTEGER CHECK (rating BETWEEN 1 AND 5),
        watchlisted INTEGER NOT NULL CHECK (watchlisted IN (0, 1)),
        PRIMARY KEY (profile_id, movie_id)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON sessions(expires_at)",
)


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt),
                          n=32768, r=8, p=1, maxmem=64 * 1024 * 1024).hex()


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Profiles:
    def __init__(self, db):
        self.db = db

    def register(self, username, password):
        username = username.strip().lower()
        if not re.fullmatch(r"[a-z0-9_]{3,32}", username) or not 12 <= len(password) <= 128:
            raise ValueError("Use a 3-32 character username and a 12-128 character password")
        salt = secrets.token_hex(16)
        ident = secrets.token_hex(16)
        digest = password_hash(password, salt)
        with self.db.connection() as conn:
            cursor = self.db.execute(conn, """INSERT INTO profiles(id, username, salt, password_hash)
                VALUES (?, ?, ?, ?) ON CONFLICT(username) DO NOTHING""", (ident, username, salt, digest))
            if cursor.rowcount != 1:
                raise ValueError("Username is unavailable")
        return {"id": ident, "username": username}

    def authenticate(self, username, password):
        if not 1 <= len(password) <= 128:
            return None
        with self.db.connection() as conn:
            row = self.db.execute(conn, "SELECT id, username, salt, password_hash FROM profiles WHERE username=?",
                                  (username.strip().lower(),)).fetchone()
        # Do password work even for an unknown user to reduce timing differences.
        computed = password_hash(password, row[2] if row else "00" * 16)
        if not row or not hmac.compare_digest(computed, row[3]):
            return None
        return {"id": row[0], "username": row[1]}

    def create_session(self, profile_id):
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with self.db.connection() as conn:
            self.db.execute(conn, "DELETE FROM sessions WHERE expires_at <= ?", (now,))
            self.db.execute(conn, "INSERT INTO sessions VALUES (?, ?, ?)",
                            (token_hash(token), profile_id, now + SESSION_SECONDS))
        return token

    def session(self, token):
        if not token or len(token) > 128:
            return None
        with self.db.connection() as conn:
            row = self.db.execute(conn, """SELECT p.id, p.username FROM sessions s
                JOIN profiles p ON p.id=s.profile_id WHERE s.token_hash=? AND s.expires_at > ?""",
                (token_hash(token), int(time.time()))).fetchone()
        return {"id": row[0], "username": row[1]} if row else None

    def logout(self, token):
        if token and len(token) <= 128:
            with self.db.connection() as conn:
                self.db.execute(conn, "DELETE FROM sessions WHERE token_hash=?", (token_hash(token),))

    def preferences(self, profile_id):
        with self.db.connection() as conn:
            rows = self.db.execute(conn, """SELECT movie_id, rating, watchlisted FROM preferences
                WHERE profile_id=? ORDER BY movie_id""", (profile_id,)).fetchall()
        return {row[0]: {"rating": row[1], "watchlisted": bool(row[2])} for row in rows}

    def save(self, profile_id, movie_id, rating, watchlisted):
        if rating is not None and (type(rating) is not int or not 1 <= rating <= 5):
            raise ValueError("Rating must be 1-5 or null")
        if type(watchlisted) is not bool:
            raise ValueError("Watchlisted must be a boolean")
        with self.db.connection() as conn:
            if not self.db.execute(conn, "SELECT 1 FROM movies WHERE id=?", (movie_id,)).fetchone():
                raise KeyError(movie_id)
            if rating is None and not watchlisted:
                self.db.execute(conn, "DELETE FROM preferences WHERE profile_id=? AND movie_id=?",
                                (profile_id, movie_id))
            else:
                self.db.execute(conn, """INSERT INTO preferences(profile_id, movie_id, rating, watchlisted)
                    VALUES (?, ?, ?, ?) ON CONFLICT(profile_id, movie_id) DO UPDATE SET
                    rating=excluded.rating, watchlisted=excluded.watchlisted""",
                    (profile_id, movie_id, rating, int(watchlisted)))
