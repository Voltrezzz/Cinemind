"""Account, session and preference persistence for the full application."""
import hashlib
import hmac
import math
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

# v1 remains immutable: existing installations upgrade atomically.
SOCIAL_SCHEMA = (
    "ALTER TABLE preferences RENAME TO preferences_v1_legacy",
    """CREATE TABLE preferences (
        profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        movie_id INTEGER NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
        rating REAL CHECK (rating >= 0.5 AND rating <= 5 AND rating*2=CAST(rating*2 AS INTEGER)),
        watchlisted INTEGER NOT NULL CHECK (watchlisted IN (0,1)),
        seen INTEGER NOT NULL CHECK (seen IN (0,1)),
        updated_at BIGINT NOT NULL,
        PRIMARY KEY(profile_id,movie_id)
    )""",
    """INSERT INTO preferences(profile_id,movie_id,rating,watchlisted,seen,updated_at)
       SELECT profile_id,movie_id,rating,watchlisted,0,0 FROM preferences_v1_legacy""",
    "DROP TABLE preferences_v1_legacy",
    "CREATE INDEX idx_preferences_movie_rating ON preferences(movie_id,rating)",
    "CREATE INDEX idx_preferences_activity ON preferences(profile_id,updated_at)",
    """CREATE TABLE friendships (
        profile_a TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        profile_b TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        requested_by TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        accepted INTEGER NOT NULL CHECK (accepted IN (0,1)),
        PRIMARY KEY(profile_a,profile_b),
        CHECK(profile_a < profile_b),
        CHECK(requested_by=profile_a OR requested_by=profile_b)
    )""",
    "CREATE INDEX idx_friendships_b ON friendships(profile_b)",
    """CREATE TABLE film_suggestions (
        sender TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        recipient TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        movie_id INTEGER NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
        created_at BIGINT NOT NULL,
        PRIMARY KEY(sender,recipient,movie_id),
        CHECK(sender<>recipient)
    )""",
    "CREATE INDEX idx_suggestions_recipient ON film_suggestions(recipient,created_at)",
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
            rows = self.db.execute(conn, """SELECT movie_id, rating, watchlisted, seen FROM preferences
                WHERE profile_id=? ORDER BY movie_id""", (profile_id,)).fetchall()
        return {row[0]: {"rating": row[1], "watchlisted": bool(row[2]), "seen": bool(row[3])} for row in rows}

    def save(self, profile_id, movie_id, rating, watchlisted, seen=None):
        if rating is not None and (type(rating) not in (int,float) or not math.isfinite(rating)
                                   or not 0.5 <= rating <= 5 or rating*2 != int(rating*2)):
            raise ValueError("Rating must be 0.5-5 in half-star steps or null")
        if type(watchlisted) is not bool or (seen is not None and type(seen) is not bool):
            raise ValueError("Watchlisted and seen must be booleans")
        with self.db.connection() as conn:
            if not self.db.execute(conn, "SELECT 1 FROM movies WHERE id=?", (movie_id,)).fetchone():
                raise KeyError(movie_id)
            if seen is None:
                previous = self.db.execute(conn, "SELECT seen FROM preferences WHERE profile_id=? AND movie_id=?",
                                           (profile_id,movie_id)).fetchone()
                seen = bool(previous and previous[0])
            if rating is None and not watchlisted and not seen:
                self.db.execute(conn, "DELETE FROM preferences WHERE profile_id=? AND movie_id=?",
                                (profile_id, movie_id))
            else:
                self.db.execute(conn, """INSERT INTO preferences(profile_id, movie_id, rating, watchlisted, seen, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(profile_id, movie_id) DO UPDATE SET
                    rating=excluded.rating, watchlisted=excluded.watchlisted, seen=excluded.seen,
                    updated_at=excluded.updated_at""",
                    (profile_id, movie_id, rating, int(watchlisted), int(seen), int(time.time())))
        return {"rating": rating, "watchlisted": watchlisted, "seen": seen}

    def community_ratings(self, movie_id):
        """Anonymous aggregate; one current rating per account."""
        with self.db.connection() as conn:
            if not self.db.execute(conn,"SELECT 1 FROM movies WHERE id=?", (movie_id,)).fetchone():
                raise KeyError(movie_id)
            rows=self.db.execute(conn, """SELECT rating,COUNT(*) FROM preferences
                WHERE movie_id=? AND rating IS NOT NULL GROUP BY rating""", (movie_id,)).fetchall()
        counts={float(rating):int(count) for rating,count in rows}
        total=sum(counts.values())
        return {"count":total,"mean":sum(r*c for r,c in counts.items())/total if total else None,
                "distribution":[{"rating":i/2,"count":counts.get(i/2,0)} for i in range(1,11)]}

    def _friend_target(self, conn, profile_id, username):
        row=self.db.execute(conn,"SELECT id FROM profiles WHERE username=?", (username.strip().lower(),)).fetchone()
        if not row or row[0]==profile_id:
            raise ValueError("Enter another existing username")
        return row[0]

    def friend_action(self, profile_id, username, action):
        with self.db.connection() as conn:
            other=self._friend_target(conn,profile_id,username)
            a,b=sorted((profile_id,other))
            if action=="request":
                count=self.db.execute(conn,"SELECT COUNT(*) FROM friendships WHERE profile_a=? OR profile_b=?",
                                      (profile_id,profile_id)).fetchone()[0]
                if count>=100:raise ValueError("Friend list/request limit reached")
                self.db.execute(conn,"""INSERT INTO friendships(profile_a,profile_b,requested_by,accepted)
                    VALUES (?,?,?,0) ON CONFLICT(profile_a,profile_b) DO NOTHING""",(a,b,profile_id))
            elif action=="accept":
                result=self.db.execute(conn,"""UPDATE friendships SET accepted=1 WHERE profile_a=? AND profile_b=?
                    AND requested_by=? AND accepted=0""",(a,b,other))
                if result.rowcount!=1:raise ValueError("No incoming friend request")
            elif action=="remove":
                self.db.execute(conn,"DELETE FROM friendships WHERE profile_a=? AND profile_b=?",(a,b))
                self.db.execute(conn,"""DELETE FROM film_suggestions WHERE (sender=? AND recipient=?)
                    OR (sender=? AND recipient=?)""",(profile_id,other,other,profile_id))
            else:raise ValueError("Invalid friend action")

    def suggest(self, profile_id, username, movie_id):
        with self.db.connection() as conn:
            other=self._friend_target(conn,profile_id,username)
            a,b=sorted((profile_id,other))
            lock=" FOR UPDATE" if self.db.postgres else ""
            if not self.db.execute(conn,"SELECT 1 FROM friendships WHERE profile_a=? AND profile_b=? AND accepted=1"+lock,
                                   (a,b)).fetchone():raise ValueError("You can only suggest movies to accepted friends")
            if not self.db.execute(conn,"SELECT 1 FROM movies WHERE id=?",(movie_id,)).fetchone():raise KeyError(movie_id)
            self.db.execute(conn,"""INSERT INTO film_suggestions(sender,recipient,movie_id,created_at)
                VALUES (?,?,?,?) ON CONFLICT(sender,recipient,movie_id) DO UPDATE SET created_at=excluded.created_at""",
                (profile_id,other,movie_id,int(time.time())))

    def social(self, profile_id):
        """Return only explicitly accepted friends' watched/rated activity."""
        with self.db.connection() as conn:
            rows=self.db.execute(conn,"""SELECT p.username,f.accepted,f.requested_by FROM friendships f
                JOIN profiles p ON p.id=CASE WHEN f.profile_a=? THEN f.profile_b ELSE f.profile_a END
                WHERE f.profile_a=? OR f.profile_b=? ORDER BY p.username LIMIT 200""",
                (profile_id,profile_id,profile_id)).fetchall()
            friends=[{"username":r[0],"status":"accepted" if r[1] else "outgoing" if r[2]==profile_id else "incoming"} for r in rows]
            activity=self.db.execute(conn,"""SELECT p.username,v.movie_id,v.rating,v.seen,v.updated_at FROM friendships f
                JOIN profiles p ON p.id=CASE WHEN f.profile_a=? THEN f.profile_b ELSE f.profile_a END
                JOIN preferences v ON v.profile_id=p.id
                WHERE (f.profile_a=? OR f.profile_b=?) AND f.accepted=1 AND (v.seen=1 OR v.rating IS NOT NULL)
                ORDER BY v.updated_at DESC,p.username,v.movie_id LIMIT 60""",(profile_id,profile_id,profile_id)).fetchall()
            suggestions=self.db.execute(conn,"""SELECT p.username,s.movie_id,s.created_at FROM film_suggestions s
                JOIN profiles p ON p.id=s.sender
                JOIN friendships f ON ((f.profile_a=s.sender AND f.profile_b=s.recipient)
                    OR (f.profile_a=s.recipient AND f.profile_b=s.sender)) AND f.accepted=1
                WHERE s.recipient=? ORDER BY s.created_at DESC,p.username,s.movie_id LIMIT 60""",(profile_id,)).fetchall()
        return {"friends":friends,
                "activity":[{"username":r[0],"movie_id":r[1],"rating":r[2],"seen":bool(r[3]),"updated_at":r[4]} for r in activity],
                "suggestions":[{"username":r[0],"movie_id":r[1],"updated_at":r[2]} for r in suggestions]}
