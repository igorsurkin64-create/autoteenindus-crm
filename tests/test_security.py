"""Security regression tests. Each test documents an attack that must keep failing."""
from __future__ import annotations

import http.client
import sqlite3
from contextlib import closing
from unittest import mock

from tests.base import FAKE_PNG, ServerTestCase
from tests.test_api import data_url

OWNER_ONLY = (
    ("PUT", "/api/settings", {"service_name": "x"}),
    ("POST", "/api/reset", {}),
    ("GET", "/api/reports", None),
    ("GET", "/api/stats", None),
    ("DELETE", "/api/vehicles/1", None),
)


class AuthTests(ServerTestCase):
    def test_owner_endpoints_require_login(self) -> None:
        for method, path, body in OWNER_ONLY:
            with self.subTest(path=path):
                self.assertEqual(self.call(method, path, body)[0], 403)

    def test_login_logout_cycle(self) -> None:
        self.assertEqual(self.call("GET", "/api/me")[1], {"role": "worker"})
        self.login()
        self.assertEqual(self.call("GET", "/api/reports")[0], 200)
        self.call("POST", "/api/logout", {})
        self.assertEqual(self.call("GET", "/api/reports")[0], 403)

    def test_session_cookie_flags(self) -> None:
        _, _, response = self.call("POST", "/api/login", {"pin": "1234"})
        cookie = response.getheader("Set-Cookie")
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)

    def test_wrong_pin_is_rejected_then_locked_out(self) -> None:
        for _ in range(5):
            self.assertEqual(self.call("POST", "/api/login", {"pin": "0000"})[0], 401)
        status, _, response = self.call("POST", "/api/login", {"pin": "1234"})  # even the right PIN is refused now
        self.assertEqual(status, 429)
        self.assertTrue(int(response.getheader("Retry-After")) > 0)

    def test_forged_cookie_is_not_owner(self) -> None:
        self.cookie = "sto_session=not-a-real-token"
        self.assertEqual(self.call("GET", "/api/reports")[0], 403)

    def test_pin_change_flow(self) -> None:
        self.login()
        self.assertTrue(self.call("GET", "/api/me")[1]["pin_is_default"])
        for bad in ("1234", "12", "x" * 40):
            self.assertEqual(self.call("PUT", "/api/settings", {"owner_pin": bad})[0], 400, bad)
        self.assertEqual(self.call("PUT", "/api/settings", {"owner_pin": "9876"})[0], 200)
        self.assertFalse(self.call("GET", "/api/me")[1]["pin_is_default"])
        self.call("POST", "/api/logout", {})
        self.assertEqual(self.call("POST", "/api/login", {"pin": "1234"})[0], 401)
        self.login("9876")

    def test_pin_is_stored_hashed(self) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            keys = dict(conn.execute("SELECT key, value FROM settings"))
        self.assertNotIn("owner_pin", keys)
        self.assertTrue(keys["owner_pin_hash"].startswith("pbkdf2_sha256$"))
        self.assertNotIn("1234", keys["owner_pin_hash"])


class DataExposureTests(ServerTestCase):
    def test_worker_cannot_read_secrets_or_payroll(self) -> None:
        for path in ("/api/settings", "/api/bootstrap"):
            payload = self.call("GET", path)[1]
            settings = payload.get("settings", payload)
            self.assertNotIn("worker_percent", settings)
            self.assertFalse([k for k in settings if "pin" in k], settings)

    def test_owner_sees_payroll_but_never_the_pin_hash(self) -> None:
        self.login()
        settings = self.call("GET", "/api/settings")[1]
        self.assertIn("worker_percent", settings)
        self.assertFalse([k for k in settings if "pin" in k])

    def test_unknown_settings_keys_are_not_stored(self) -> None:
        self.login()
        self.call("PUT", "/api/settings", {"evil": "x", "owner_pin_hash": "pbkdf2_sha256$1$00$00"})
        with closing(sqlite3.connect(self.db_path)) as conn:
            self.assertIsNone(conn.execute("SELECT 1 FROM settings WHERE key = 'evil'").fetchone())
        self.login()  # the pin hash was not overwritten by the attacker

    def test_dangerous_urls_are_refused(self) -> None:
        self.login()
        for url in ("javascript:alert(1)", "data:text/html,x", "file:///c:/windows/win.ini", "//evil.com"):
            self.assertEqual(self.call("PUT", "/api/settings", {"parts_site_url": url})[0], 400, url)


class RequestGuardTests(ServerTestCase):
    def test_csrf_text_plain_post_is_rejected(self) -> None:
        status, _, _ = self.call("POST", "/api/orders", raw=b'{"plate":"X 1","scheduled_date":"2026-12-05"}',
                                 headers={"Content-Type": "text/plain"})
        self.assertEqual(status, 415)
        self.assertEqual(self.call("GET", "/api/orders")[1], [])

    def test_cross_origin_writes_are_rejected(self) -> None:
        body = {"plate": "X 1", "scheduled_date": "2026-12-05"}
        self.assertEqual(self.call("POST", "/api/orders", body, headers={"Origin": "https://evil.example"})[0], 403)
        self.assertEqual(self.call("POST", "/api/orders", body, headers={"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.call("POST", "/api/orders", body, headers={"Origin": f"http://127.0.0.1:{self.port}"})[0], 201)

    def test_dns_rebinding_host_is_rejected(self) -> None:
        self.assertEqual(self.call("GET", "/api/bootstrap", headers={"Host": "evil.example.com"})[0], 403)
        for host in (f"127.0.0.1:{self.port}", "localhost", "garage-pc:8765", "192.168.0.14:8765"):
            self.assertEqual(self.call("GET", "/api/bootstrap", headers={"Host": host})[0], 200, host)

    def test_oversized_json_is_refused_without_reading_it(self) -> None:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.putrequest("POST", "/api/orders")
        conn.putheader("Content-Type", "application/json")
        conn.putheader("Content-Length", str(50_000_000))
        conn.endheaders()
        self.assertEqual(conn.getresponse().status, 413)
        conn.close()

    def test_non_finite_numbers_are_rejected(self) -> None:
        order = self.make_order()
        for literal in (b"NaN", b"Infinity", b"-Infinity", b"1e999"):
            raw = b'{"title":"x","price":' + literal + b"}"
            self.assertEqual(self.call("POST", f"/api/orders/{order['id']}/works", raw=raw)[0], 400, literal)

    def test_malformed_json_and_wrong_types(self) -> None:
        for raw in (b"{not json", b"[1,2,3]", b'"string"', b"\xff\xfe"):
            self.assertEqual(self.call("POST", "/api/orders", raw=raw)[0], 400, raw)
        self.assertEqual(self.call("POST", "/api/orders", {"plate": {"a": 1}, "scheduled_date": "2026-12-05"})[0], 400)

    def test_uploads_must_be_real_images(self) -> None:
        order = self.make_order()
        url = f"/api/orders/{order['id']}/photos"
        self.assertEqual(self.call("POST", url, {"data_url": data_url(b"<html><script>alert(1)</script>", "image/png")})[0], 400)
        self.assertEqual(self.call("POST", url, {"data_url": "data:text/html;base64,PGI+"})[0], 400)
        self.assertEqual(self.call("POST", url, {"data_url": "data:image/png;base64,@@@"})[0], 400)
        self.assertEqual(self.call("POST", url, {"data_url": data_url(FAKE_PNG + b"\x00" * (6 * 1024 * 1024))})[0], 413)

    def test_static_path_traversal_is_blocked(self) -> None:
        for path in ("/../config.py", "/..%5cconfig.py", "/%2e%2e/config.py", "/..%2fdb.py", "/uploads/../config.py",
                     "/static/../server.py", "/config.py", "/server.py", "/autoservice.db", "/uploads/..%5c..%5cconfig.py",
                     "/index.html%00.css"):
            with self.subTest(path=path):
                status, body, _ = self.call("GET", path)
                self.assertEqual(status, 404)
                self.assertNotIn(b"import", body if isinstance(body, bytes) else b"")
        self.assertEqual(self.call("GET", "/index.html")[0], 200)

    def test_security_headers_present(self) -> None:
        for path in ("/", "/api/bootstrap", "/styles.css"):
            _, _, response = self.call("GET", path)
            headers = {k.lower(): v for k, v in response.getheaders()}
            self.assertIn("script-src 'self'", headers["content-security-policy"], path)
            self.assertNotIn("script-src 'self' 'unsafe-inline'", headers["content-security-policy"])
            self.assertEqual(headers["x-content-type-options"], "nosniff")
            self.assertEqual(headers["x-frame-options"], "DENY")
            self.assertNotIn("python", headers.get("server", "").lower())

    def test_internal_errors_do_not_leak_details(self) -> None:
        with mock.patch("services.orders.list_parts", side_effect=RuntimeError(r"secret C:\Users\Igor\token")):
            with self.assertLogs("autoteenindus", level="ERROR"):  # the error IS logged server-side
                status, body, _ = self.call("GET", "/api/parts")
        self.assertEqual(status, 500)
        self.assertEqual(body, {"error": "Serveri viga"})

    def test_unknown_routes_and_methods(self) -> None:
        self.assertEqual(self.call("GET", "/api/git-update")[0], 404)  # the remote `git pull` endpoint is gone
        self.assertEqual(self.call("POST", "/api/git-update", {})[0], 404)
        self.assertEqual(self.call("DELETE", "/api/settings")[0], 405)
        self.assertEqual(self.call("GET", "/api/orders/abc")[0], 404)
