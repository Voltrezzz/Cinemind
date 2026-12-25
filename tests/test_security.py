import unittest

from cinemind.security import SecurityMiddleware, SlidingWindowLimiter


class SecurityTests(unittest.TestCase):
    def test_window_and_capacity(self):
        now = [0.0]
        limiter = SlidingWindowLimiter(clock=lambda: now[0], max_keys=2)
        self.assertIsNone(limiter.retry_after("one", 2, 10))
        self.assertIsNone(limiter.retry_after("one", 2, 10))
        self.assertEqual(limiter.retry_after("one", 2, 10), 10)
        self.assertIsNone(limiter.retry_after("two", 2, 10))
        self.assertEqual(limiter.retry_after("three", 2, 10), 10)
        now[0] = 10
        self.assertIsNone(limiter.retry_after("three", 2, 10))
        self.assertIsNone(limiter.retry_after("one", 2, 10))

    def run_request(self, guard, path, method="GET", headers=(), chunks=()):
        sent = []
        messages = iter([{"type":"http.request", "body":part, "more_body":i+1<len(chunks)}
                         for i, part in enumerate(chunks)] or [{"type":"http.request", "body":b"", "more_body":False}])
        async def receive():
            return next(messages, {"type":"http.disconnect"})
        async def send(message):
            sent.append(message)
        # The in-memory ASGI stubs never suspend, so drive this coroutine
        # directly without opening asyncio's OS-level wakeup sockets.
        operation = guard({"type":"http", "path":path, "method":method,
                           "headers":list(headers), "client":("127.0.0.1", 123)}, receive, send)
        try:
            operation.send(None)
        except StopIteration:
            pass
        else:
            operation.close()
            self.fail("The pure middleware test unexpectedly suspended")
        return sent

    @staticmethod
    async def echo(scope, receive, send):
        message = await receive()
        await send({"type":"http.response.start", "status":200, "headers":[]})
        await send({"type":"http.response.body", "body":message.get("body", b"")})

    def test_action_header_and_streaming_body_limit(self):
        guard = SecurityMiddleware(self.echo)
        path = "/api/auth/login"
        denied = self.run_request(guard, path, "POST", chunks=(b"{}",))
        self.assertEqual(denied[0]["status"], 403)
        self.assertEqual(dict(denied[0]["headers"])[b"cache-control"], b"no-store")
        header = [(b"x-cinemind-action", b"1")]
        accepted = self.run_request(guard, path, "POST", header, chunks=(b"{",b"}"))
        self.assertEqual(accepted[1]["body"], b"{}")
        denied = self.run_request(guard, path, "POST", header, chunks=(b"a"*9000,b"b"*9000))
        self.assertEqual(denied[0]["status"], 413)

    def test_auth_rate_limit_and_security_headers(self):
        guard = SecurityMiddleware(self.echo)
        header = [(b"x-cinemind-action", b"1")]
        for _ in range(10):
            self.assertEqual(self.run_request(guard, "/api/auth/login", "POST", header)[0]["status"], 200)
        limited = self.run_request(guard, "/api/auth/login", "POST", header)
        self.assertEqual(limited[0]["status"], 429)
        self.assertIn(b"retry-after", dict(limited[0]["headers"]))
        response = self.run_request(guard, "/")
        headers = dict(response[0]["headers"])
        self.assertEqual(headers[b"x-content-type-options"], b"nosniff")
        self.assertEqual(headers[b"x-frame-options"], b"DENY")
        self.assertIn(b"https://image.tmdb.org", headers[b"content-security-policy"])

    def test_origin_fetch_metadata_and_content_length(self):
        path='/api/auth/login';guard=SecurityMiddleware(self.echo)
        base=[(b'x-cinemind-action',b'1'),(b'host',b'localhost:8000')]
        accepted=self.run_request(guard,path,'POST',base+[(b'origin',b'http://localhost:8000'),(b'sec-fetch-site',b'same-origin'),(b'content-length',b'2')],(b'{}',))
        self.assertEqual(accepted[0]['status'],200)
        for headers in ([(b'origin',b'https://other.invalid')],[(b'origin',b'null')],[(b'sec-fetch-site',b'cross-site')],[(b'sec-fetch-site',b'same-site')],[(b'origin',b'http://localhost:8000'),(b'origin',b'http://localhost:8000')]):
            self.assertEqual(self.run_request(guard,path,'POST',base+headers,(b'{}',))[0]['status'],403)
        for length,status in ((b'99999',413),(b'-1',400),(b'3',400)):
            self.assertEqual(self.run_request(guard,path,'POST',base+[(b'content-length',length)],(b'{}',))[0]['status'],status)

    def test_explicit_https_origin_for_tls_terminating_host(self):
        guard=SecurityMiddleware(self.echo,public_origin='https://cinema.example')
        path='/api/me/friends';base=[(b'x-cinemind-action',b'1'),(b'host',b'internal:8000')]
        self.assertEqual(self.run_request(guard,path,'POST',base+[(b'origin',b'https://cinema.example'),(b'sec-fetch-site',b'same-origin')],(b'{}',))[0]['status'],200)
        self.assertEqual(self.run_request(guard,path,'POST',base+[(b'origin',b'https://evil.example'),(b'x-forwarded-host',b'cinema.example')],(b'{}',))[0]['status'],403)
        with self.assertRaises(ValueError):SecurityMiddleware(self.echo,public_origin='http://cinema.example')
