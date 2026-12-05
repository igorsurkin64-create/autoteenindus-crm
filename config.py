"""Central configuration: paths, limits and defaults (single source of truth)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))

# Read-only resources live in the bundle (PyInstaller) or next to the sources.
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
STATIC_DIR = BUNDLE_DIR / "static"

# User data lives next to the .exe (or the sources) so it survives updates.
DATA_DIR = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent
DB_PATH = DATA_DIR / "autoservice.db"
UPLOADS_DIR = DATA_DIR / "uploads"

DEFAULT_HOST = os.environ.get("AUTOSERVICE_HOST", "0.0.0.0")
DEFAULT_PORT = int(os.environ.get("AUTOSERVICE_PORT", "8765"))

# Request limits (protect against memory exhaustion and slow clients).
MAX_JSON_BYTES = 64 * 1024
MAX_PHOTO_BYTES = 6 * 1024 * 1024
MAX_PHOTO_REQUEST_BYTES = MAX_PHOTO_BYTES * 4 // 3 + 4096  # base64 overhead
REQUEST_TIMEOUT_SECONDS = 20

# Owner authentication.
SESSION_COOKIE = "sto_session"
SESSION_IDLE_SECONDS = 15 * 60
LOGIN_MAX_FAILURES = 5
LOGIN_LOCK_SECONDS = 5 * 60
DEFAULT_PIN = "1234"  # only used to seed a fresh database; the UI nags until it is changed
PBKDF2_ITERATIONS = 240_000
