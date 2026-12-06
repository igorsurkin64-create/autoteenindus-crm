"""SQLite access: connection management, schema and migrations."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import config
from auth import hash_pin

SCHEMA_VERSION = 2

# Settings visible to everyone / only to the owner. Anything else is internal.
DEFAULT_SETTINGS: dict[str, str] = {
    "service_name": "Autoteenindus (1 tõstuk)",
    "owner_name": "Omanik",
    "worker_name": "Töötaja",
    "worker_percent": "40",
    "parts_site_url": "https://aeromotors.ee/",
    "parts_site_name": "Aeromotors.ee",
    "mnt_site_url": "https://eteenindus.mnt.ee/public/soidukTaustakontroll.jsf",
    "morning_shift_end": "17:00",
    "quick_works": (
        '[{"title":"Õli ja filtrite vahetus","price":45},{"title":"Rehvivahetus (4 tk)","price":55},'
        '{"title":"Piduriklotside vahetus","price":50},{"title":"Veermiku kontroll","price":25},'
        '{"title":"Arvutidiagnostika","price":35}]'
    ),
}

_TABLES = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    last_name TEXT NOT NULL DEFAULT '',
    first_name TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    phone_digits TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS vehicles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL,
    plate TEXT NOT NULL,
    plate_normalized TEXT NOT NULL UNIQUE,
    make_model TEXT NOT NULL DEFAULT '',
    vin TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    next_visit_notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vehicle_id INTEGER NOT NULL,
    scheduled_date TEXT NOT NULL,
    scheduled_time TEXT NOT NULL DEFAULT '09:00',
    duration_hours INTEGER NOT NULL DEFAULT 1,
    shift_type TEXT NOT NULL DEFAULT 'worker',
    master_role TEXT NOT NULL DEFAULT 'worker',
    status TEXT NOT NULL DEFAULT 'scheduled',
    mileage INTEGER DEFAULT NULL,
    complaint TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    payment_method TEXT NOT NULL DEFAULT '',
    payment_status TEXT NOT NULL DEFAULT 'paid',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (vehicle_id) REFERENCES vehicles(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS order_photos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    filename TEXT NOT NULL,
    caption TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS order_works (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    price REAL NOT NULL DEFAULT 0,
    master_role TEXT NOT NULL DEFAULT 'worker',
    done INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS order_parts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    article TEXT NOT NULL DEFAULT '',
    qty INTEGER NOT NULL DEFAULT 1,
    cost_price REAL NOT NULL DEFAULT 0,
    sell_price REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'to_order',
    supplier_url TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE
);
"""

_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_orders_date ON orders(scheduled_date);
CREATE INDEX IF NOT EXISTS idx_orders_vehicle ON orders(vehicle_id);
CREATE INDEX IF NOT EXISTS idx_works_order ON order_works(order_id);
CREATE INDEX IF NOT EXISTS idx_parts_order ON order_parts(order_id);
CREATE INDEX IF NOT EXISTS idx_photos_order ON order_photos(order_id);
CREATE INDEX IF NOT EXISTS idx_vehicles_client ON vehicles(client_id);
CREATE INDEX IF NOT EXISTS idx_clients_phone ON clients(phone_digits);
"""

# Columns added after the first release; applied to databases created by older versions.
_LEGACY_COLUMNS = (
    ("orders", "payment_method", "TEXT NOT NULL DEFAULT ''"),
    ("orders", "payment_status", "TEXT NOT NULL DEFAULT 'paid'"),
    ("orders", "mileage", "INTEGER DEFAULT NULL"),
    ("orders", "duration_hours", "INTEGER NOT NULL DEFAULT 1"),
    ("vehicles", "next_visit_notes", "TEXT NOT NULL DEFAULT ''"),
    ("clients", "phone_digits", "TEXT NOT NULL DEFAULT ''"),
)


@contextmanager
def connect(db_path: Path | str) -> Iterator[sqlite3.Connection]:
    """One connection = one transaction: commit on success, roll back on any error."""
    conn = sqlite3.connect(str(db_path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}  # table is a constant


def _digits(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())


def _migrate_pin(conn: sqlite3.Connection) -> None:
    """Replace the legacy plaintext `owner_pin` setting with a salted PBKDF2 hash."""
    has_hash = conn.execute("SELECT 1 FROM settings WHERE key = 'owner_pin_hash'").fetchone()
    legacy = conn.execute("SELECT value FROM settings WHERE key = 'owner_pin'").fetchone()
    if not has_hash:
        pin = (legacy["value"] if legacy else "").strip() or config.DEFAULT_PIN
        conn.execute("INSERT INTO settings (key, value) VALUES ('owner_pin_hash', ?)", (hash_pin(pin),))
        conn.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES ('owner_pin_default', ?)",
            ("1" if pin == config.DEFAULT_PIN else "0",),
        )
    conn.execute("DELETE FROM settings WHERE key = 'owner_pin'")


def init_db(db_path: Path | str) -> None:
    with connect(db_path) as conn:
        conn.executescript(_TABLES)
        for table, column, definition in _LEGACY_COLUMNS:
            if column not in _columns(conn, table):
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")  # constants only
        for row in conn.execute("SELECT id, phone FROM clients WHERE phone != '' AND phone_digits = ''").fetchall():
            conn.execute("UPDATE clients SET phone_digits = ? WHERE id = ?", (_digits(row["phone"]), row["id"]))
        conn.executescript(_INDEXES)
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, value))
        _migrate_pin(conn)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
