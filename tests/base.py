"""Shared test fixture: a real server on a random port with a throw-away database."""
from __future__ import annotations

import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any

from server import create_server

# Smallest byte strings that pass the server's content sniffing.
FAKE_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
FAKE_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


class ServerTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        self.uploads = Path(self.tmp.name) / "uploads"
        self.server = create_server("127.0.0.1", 0, self.db_path, self.uploads)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.cookie: str | None = None

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def call(
        self,
        method: str,
        path: str,
        body: Any = None,
        *,
        headers: dict[str, str] | None = None,
        raw: bytes | None = None,
    ) -> tuple[int, Any, http.client.HTTPResponse]:
        send_headers = {"Content-Type": "application/json", **(headers or {})}
        if self.cookie:
            send_headers["Cookie"] = self.cookie
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(method, path, body=data, headers=send_headers)
            response = conn.getresponse()
            payload = response.read()
        finally:
            conn.close()
        set_cookie = response.getheader("Set-Cookie")
        if set_cookie:
            pair = set_cookie.split(";")[0]
            self.cookie = pair if pair.split("=", 1)[1] else None
        try:
            parsed: Any = json.loads(payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            parsed = payload
        return response.status, parsed, response

    def login(self, pin: str = "1234") -> None:
        status, body, _ = self.call("POST", "/api/login", {"pin": pin})
        self.assertEqual(status, 200, body)

    def make_order(self, plate: str = "123 ABC", **extra: Any) -> dict[str, Any]:
        payload = {"plate": plate, "scheduled_date": "2026-12-05", "last_name": "Tamm", "phone": "+372 5111 2222", **extra}
        status, body, _ = self.call("POST", "/api/orders", payload)
        self.assertEqual(status, 201, body)
        return body
