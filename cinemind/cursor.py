"""Opaque, strictly validated seek cursor bound to a source and catalog revision."""
import base64
import json


class StaleCursor(ValueError):
    pass


def encode_cursor(source, revision, votes, movie_id):
    payload = json.dumps([1, source, revision, votes, movie_id], separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(payload).decode().rstrip("=")


def decode_cursor(token, source, revision):
    if not isinstance(token, str) or not 1 <= len(token) <= 200:
        raise ValueError("Invalid feed cursor")
    try:
        data = json.loads(base64.b64decode(token + "=" * (-len(token) % 4), altchars=b"-_", validate=True))
        version, namespace, generation, votes, movie_id = data
        if type(version) is not int or version != 1 or namespace != source or any(type(n) is not int for n in (generation,votes,movie_id)):
            raise ValueError
        if not 0 <= generation <= 2**63-1 or not 0 <= votes <= 2**31-1 or not -2**31 <= movie_id <= 2**31-1:
            raise ValueError
    except (ValueError, TypeError, UnicodeError, OverflowError):
        raise ValueError("Invalid feed cursor") from None
    if generation != revision:
        raise StaleCursor("Catalog changed; restart the feed from its first page")
    return votes, movie_id
