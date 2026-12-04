import sqlite3
import sys
from pathlib import Path
from typing import Any

APP_DATA_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
DEFAULT_DB_PATH = APP_DATA_DIR / "autoservice.db"

DEFAULT_SETTINGS = {
    "service_name": "Autoteenindus (1 tõstuk)",
    "owner_name": "Omanik",
    "worker_name": "Töötaja",
    "worker_percent": "40",
    "parts_site_url": "https://aeromotors.ee/",
    "parts_site_name": "Aeromotors.ee",
    "mnt_site_url": "https://eteenindus.mnt.ee/public/soidukTaustakontroll.jsf",
    "morning_shift_end": "17:00",
    "owner_pin": "1234",
    "quick_works": '[{"title":"Õli ja filtrite vahetus","price":45},{"title":"Rehvivahetus (4 tk)","price":55},{"title":"Piduriklotside vahetus","price":50},{"title":"Veermiku kontroll","price":25},{"title":"Arvutidiagnostika","price":35}]',
}


def normalize_plate(plate: str) -> str:
    """Normalize license plate for consistent search and storage."""
    return "".join(plate.upper().split())


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    conn = get_connection(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                last_name TEXT NOT NULL DEFAULT '',
                first_name TEXT NOT NULL DEFAULT '',
                phone TEXT NOT NULL DEFAULT '',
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
        )
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (key, value),
            )
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(orders)").fetchall()}
        if "payment_method" not in cols:
            conn.execute("ALTER TABLE orders ADD COLUMN payment_method TEXT NOT NULL DEFAULT ''")
        if "payment_status" not in cols:
            conn.execute("ALTER TABLE orders ADD COLUMN payment_status TEXT NOT NULL DEFAULT 'paid'")
        if "mileage" not in cols:
            conn.execute("ALTER TABLE orders ADD COLUMN mileage INTEGER DEFAULT NULL")

        vcols = {r["name"] for r in conn.execute("PRAGMA table_info(vehicles)").fetchall()}
        if "next_visit_notes" not in vcols:
            conn.execute("ALTER TABLE vehicles ADD COLUMN next_visit_notes TEXT NOT NULL DEFAULT ''")
        conn.commit()
    finally:
        conn.close()


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]
