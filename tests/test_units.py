"""Unit tests for validation, authentication primitives and database migration."""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import validation as val
from auth import SessionManager, hash_pin, verify_pin
from db import init_db


class ValidationTests(unittest.TestCase):
    def test_text_strips_control_chars_and_limits_length(self) -> None:
        self.assertEqual(val.text("  a\x00b\n c  ", "x"), "ab c")
        self.assertEqual(val.text("a\nb", "x", multiline=True), "a\nb")
        with self.assertRaises(val.ValidationError):
            val.text("x" * 11, "x", max_len=10)
        with self.assertRaises(val.ValidationError):
            val.text(["list"], "x")
        with self.assertRaises(val.ValidationError):
            val.text("  ", "x", required=True)

    def test_money(self) -> None:
        self.assertEqual(val.money("12,5", "x"), 12.5)
        self.assertEqual(val.money(0.1 + 0.2, "x"), 0.3)
        for bad in (float("nan"), float("inf"), True, "abc", 10**9, -1):
            with self.subTest(bad=bad), self.assertRaises(val.ValidationError):
                val.money(bad, "x")
        self.assertEqual(val.money(-5, "x", allow_negative=True), -5)

    def test_integer_dates_and_choices(self) -> None:
        self.assertIsNone(val.integer("", "x", min_value=0, max_value=5))
        self.assertEqual(val.integer("3", "x", min_value=0, max_value=5), 3)
        for bad in ("3.5", "9", True, "1e3"):
            with self.subTest(bad=bad), self.assertRaises(val.ValidationError):
                val.integer(bad, "x", min_value=0, max_value=5)
        self.assertEqual(val.iso_date("2026-02-28", "d"), "2026-02-28")
        for bad in ("2026-02-30", "28.02.2026", "2026-2-3"):
            with self.subTest(bad=bad), self.assertRaises(val.ValidationError):
                val.iso_date(bad, "d")
        self.assertEqual(val.hhmm("", "t"), "09:00")
        with self.assertRaises(val.ValidationError):
            val.hhmm("24:00", "t")
        with self.assertRaises(val.ValidationError):
            val.choice("x", ("a", "b"), "c")

    def test_urls_plates_phones(self) -> None:
        self.assertEqual(val.http_url("https://a.ee/?q={plate}", "u"), "https://a.ee/?q={plate}")
        for bad in ("javascript:alert(1)", "ftp://x", "https://", "//x.ee"):
            with self.subTest(bad=bad), self.assertRaises(val.ValidationError):
                val.http_url(bad, "u")
        self.assertEqual(val.plate("123 abc", "p"), "123 ABC")
        self.assertEqual(val.plate("123abc", "p"), "123 ABC")
        self.assertEqual(val.plate("45ab", "p"), "45 AB")
        with self.assertRaises(val.ValidationError):
            val.plate("<b>", "p")
        with self.assertRaises(val.ValidationError):
            val.phone("12; DROP TABLE", "p")

    def test_json_parser_rejects_non_finite_constants(self) -> None:
        with self.assertRaises(val.ValidationError):
            val.parse_json_body(b'{"a": NaN}')


class AuthTests(unittest.TestCase):
    def test_pin_hash_roundtrip(self) -> None:
        stored = hash_pin("4321", iterations=1000)
        self.assertTrue(verify_pin("4321", stored))
        self.assertFalse(verify_pin("4322", stored))
        self.assertNotEqual(hash_pin("4321", iterations=1000), stored)  # random salt
        for garbage in ("", "plain", "a$b$c$d", "pbkdf2_sha256$x$zz$zz"):
            self.assertFalse(verify_pin("4321", garbage))

    def test_sessions_expire_when_idle_and_slide_when_used(self) -> None:
        now = [0.0]
        sessions = SessionManager(idle_seconds=100, clock=lambda: now[0])
        token = sessions.create()
        now[0] = 90
        self.assertTrue(sessions.is_owner(token))   # renews the window
        now[0] = 180
        self.assertTrue(sessions.is_owner(token))
        now[0] = 281
        self.assertFalse(sessions.is_owner(token))  # idle for more than 100s
        self.assertFalse(sessions.is_owner(None))
        sessions.destroy(token)

    def test_background_polling_does_not_keep_a_session_alive(self) -> None:
        now = [0.0]
        sessions = SessionManager(idle_seconds=100, clock=lambda: now[0])
        token = sessions.create()
        for tick in (60, 120, 180):  # an open tab polling /api/me every minute
            now[0] = tick
            if tick < 100:
                self.assertTrue(sessions.is_owner(token, touch=False))
        now[0] = 101
        self.assertFalse(sessions.is_owner(token, touch=False))  # expired despite the polling

    def test_lockout_applies_and_expires(self) -> None:
        now = [0.0]
        sessions = SessionManager(max_failures=3, lock_seconds=60, clock=lambda: now[0])
        for _ in range(3):
            self.assertEqual(sessions.lock_remaining("1.2.3.4"), 0)
            sessions.register_failure("1.2.3.4")
        self.assertGreater(sessions.lock_remaining("1.2.3.4"), 0)
        self.assertEqual(sessions.lock_remaining("5.6.7.8"), 0)  # per client
        now[0] = 61
        self.assertEqual(sessions.lock_remaining("1.2.3.4"), 0)
        sessions.register_failure("1.2.3.4")  # counter restarted after the lock expired
        self.assertEqual(sessions.lock_remaining("1.2.3.4"), 0)


class MigrationTests(unittest.TestCase):
    def test_legacy_database_is_upgraded_without_losing_data(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.db"
            with closing(sqlite3.connect(path)) as conn:
                conn.executescript(
                    """
                    CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                    INSERT INTO settings VALUES ('owner_pin', '4321');
                    CREATE TABLE clients (id INTEGER PRIMARY KEY AUTOINCREMENT, last_name TEXT NOT NULL DEFAULT '',
                        first_name TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL DEFAULT '');
                    INSERT INTO clients (last_name, phone) VALUES ('Tamm', '+372 5123 4567');
                    """
                )
            init_db(path)
            init_db(path)  # idempotent
            with closing(sqlite3.connect(path)) as conn:
                conn.row_factory = sqlite3.Row
                settings = {r["key"]: r["value"] for r in conn.execute("SELECT * FROM settings")}
                client = conn.execute("SELECT * FROM clients").fetchone()
                version = conn.execute("PRAGMA user_version").fetchone()[0]
            self.assertNotIn("owner_pin", settings)
            self.assertTrue(verify_pin("4321", settings["owner_pin_hash"]))  # old PIN keeps working
            self.assertEqual(settings["owner_pin_default"], "0")
            self.assertEqual((client["last_name"], client["phone_digits"]), ("Tamm", "37251234567"))
            self.assertEqual(version, 2)


if __name__ == "__main__":
    unittest.main()
