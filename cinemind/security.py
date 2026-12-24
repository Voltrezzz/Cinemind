"""Bounded, process-local request protections for the development API.

These controls supplement (not replace) ingress limits, HTTPS and deployment
configuration. The peer address is supplied by the ASGI server, not by an
arbitrary X-Forwarded-For header read here.
"""
from collections import deque
from math import ceil
from threading import Lock
from time import monotonic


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

    def __init__(self, app, limiter=None):
        self.app = app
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
                }
                if private:
                    security[b"cache-control"] = b"no-store"
                if path == "/":
                    # Both the shipped static fallback and React build use local
                    # scripts and TMDB images. The separate API docs use their
                    # own assets and are not subject to this frontend CSP.
                    security[b"content-security-policy"] = (b"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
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
            if [value for key, value in headers if key.lower() == b"x-cinemind-action"] != [b"1"]:
                await reject(403)
                return
        if api and method in {"POST", "PUT", "PATCH"}:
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
