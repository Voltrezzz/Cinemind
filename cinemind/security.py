"""Bounded, process-local request protections for the development API.

These controls supplement (not replace) ingress limits, HTTPS and deployment
configuration. The peer address is supplied by the ASGI server, not by an
arbitrary X-Forwarded-For header read here.
"""
from collections import deque
from math import ceil
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit


def _origin(value):
    try:
        parsed=urlsplit(value.decode("ascii"))
        if parsed.scheme not in {"http","https"} or not parsed.hostname or parsed.username is not None or parsed.password is not None or parsed.path or parsed.query or parsed.fragment:
            return None
        return parsed.scheme,parsed.hostname.lower(),parsed.port or (443 if parsed.scheme=="https" else 80)
    except (UnicodeError,ValueError):return None


def same_origin_action(scope,headers,public_origin=None):
    """Accept same-origin browser writes or explicit non-browser clients, never forwarded host claims."""
    fetch=[v for k,v in headers if k.lower()==b"sec-fetch-site"]
    if fetch and (len(fetch)!=1 or fetch[0] not in {b"same-origin",b"none"}):return False
    origins=[v for k,v in headers if k.lower()==b"origin"]
    if not origins:return True
    hosts=[v for k,v in headers if k.lower()==b"host"]
    if len(origins)!=1 or len(hosts)!=1:return False
    expected=public_origin or _origin(scope.get("scheme","http").encode("ascii")+b"://"+hosts[0])
    return expected is not None and _origin(origins[0])==expected


class SlidingWindowLimiter:
    def __init__(self, clock=monotonic, max_keys=4096):
        if max_keys < 1:
            raise ValueError("max_keys must be positive")
        self.clock, self.max_keys = clock, max_keys
        self.buckets = {}
        self.lock = Lock()

    def retry_after(self, key, limit, window):
        """Return None on acceptance; otherwise seconds until a new attempt."""
        with self.lock:
            now = self.clock()
            if key not in self.buckets and len(self.buckets) >= self.max_keys:
                self.buckets = {k: (events, span) for k, (events, span) in self.buckets.items()
                                if events and events[-1] > now - span}
                if len(self.buckets) >= self.max_keys:
                    return max(1, ceil(min(events[-1] + span - now for events, span in self.buckets.values())))
            events, _ = self.buckets.setdefault(key, (deque(), window))
            while events and events[0] <= now - window:
                events.popleft()
            if len(events) >= limit:
                return max(1, ceil(events[0] + window - now))
            events.append(now)
            return None


class SecurityMiddleware:
    BODY_LIMIT = 16 * 1024

    def __init__(self, app, limiter=None, public_origin=""):
        self.app = app
        self.public_origin = _origin(public_origin.encode("ascii")) if public_origin else None
        if public_origin and (not self.public_origin or self.public_origin[0]!="https"):
            raise ValueError("CINEMIND_PUBLIC_ORIGIN must be an exact HTTPS origin")
        self.limiter = limiter if limiter is not None else SlidingWindowLimiter()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path, method = scope["path"], scope["method"]
        private = path.startswith(("/api/auth/", "/api/me"))
        api = path.startswith("/api/")
        headers = scope.get("headers", [])

        async def protected_send(message):
            if message["type"] == "http.response.start":
                values = list(message.get("headers", []))
                security = {
                    b"x-content-type-options": b"nosniff",
                    b"x-frame-options": b"DENY",
                    b"referrer-policy": b"strict-origin-when-cross-origin",
                    b"permissions-policy": b"camera=(), microphone=(), geolocation=()",
                }
                if private:
                    security[b"cache-control"] = b"no-store"
                if path == "/":
                    # Allow only the YouTube player API and its player frames
                    # alongside local scripts and TMDB images.
                    security[b"content-security-policy"] = (b"default-src 'self'; script-src 'self' https://www.youtube.com; frame-src https://www.youtube-nocookie.com https://www.youtube.com; style-src 'self' 'unsafe-inline'; "
                        b"img-src 'self' https://image.tmdb.org https://www.themoviedb.org data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
                values = [(k, v) for k, v in values if k.lower() not in security]
                message = {**message, "headers": values + list(security.items())}
            await send(message)

        async def reject(status, extra=()):
            await protected_send({"type": "http.response.start", "status": status, "headers": list(extra)})
            await protected_send({"type": "http.response.body", "body": b""})

        if api:
            peer = (scope.get("client") or ("unknown",))[0]
            if path.rstrip("/") in {"/api/auth/register", "/api/auth/login"}:
                group, limit = "auth", 10
            elif path.rstrip("/") == "/api/semantic-search":
                group, limit = "semantic", 12
            elif path.rstrip("/").endswith("/recommendations"):
                group, limit = "recommendation", 90
            else:
                group, limit = "general", 180
            retry = self.limiter.retry_after((peer, group), limit, 60)
            if retry is not None:
                await reject(429, ((b"retry-after", str(retry).encode("ascii")),))
                return

        if private and method not in {"GET", "HEAD", "OPTIONS"}:
            if [value for key, value in headers if key.lower() == b"x-cinemind-action"] != [b"1"] or not same_origin_action(scope,headers,self.public_origin):
                await reject(403)
                return
        if api and method in {"POST", "PUT", "PATCH", "DELETE"}:
            lengths=[v for k,v in headers if k.lower()==b"content-length"]
            if lengths:
                if len(lengths)!=1 or not lengths[0].isdigit() or len(lengths[0])>10:
                    await reject(400);return
                if int(lengths[0])>self.BODY_LIMIT:
                    await reject(413);return
            chunks = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                part = message.get("body", b"")
                if len(chunks) + len(part) > self.BODY_LIMIT:
                    await reject(413)
                    return
                chunks.extend(part)
                if not message.get("more_body", False):
                    break
            if lengths and len(chunks)!=int(lengths[0]):
                await reject(400);return
            replayed = False

            async def bounded_receive():
                nonlocal replayed
                if not replayed:
                    replayed = True
                    return {"type": "http.request", "body": bytes(chunks), "more_body": False}
                return await receive()

            await self.app(scope, bounded_receive, protected_send)
            return
        await self.app(scope, receive, protected_send)
