"""Application settings: public/owner visibility, validation and the owner PIN."""
from __future__ import annotations

import json
import sqlite3
from typing import Any, Mapping

import config
import validation as v
from auth import hash_pin
from db import DEFAULT_SETTINGS

PUBLIC_KEYS = (
    "service_name",
    "owner_name",
    "worker_name",
    "parts_site_url",
    "parts_site_name",
    "mnt_site_url",
    "morning_shift_end",
    "quick_works",
)
OWNER_KEYS = ("worker_percent",)  # how the worker is paid is not for the worker's eyes


def _stored(conn: sqlite3.Connection) -> dict[str, str]:
    return {row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM settings")}


def get_settings(conn: sqlite3.Connection, *, owner: bool = False) -> dict[str, str]:
    stored = _stored(conn)
    keys = PUBLIC_KEYS + (OWNER_KEYS if owner else ())
    return {key: stored.get(key, DEFAULT_SETTINGS[key]) for key in keys}


def get_pin_hash(conn: sqlite3.Connection) -> str:
    row = conn.execute("SELECT value FROM settings WHERE key = 'owner_pin_hash'").fetchone()
    return row["value"] if row else ""


def pin_is_default(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT value FROM settings WHERE key = 'owner_pin_default'").fetchone()
    return bool(row) and row["value"] == "1"


def clean_quick_works(raw: Any) -> str:
    data = raw
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            raise v.ValidationError("Kiirtööde nimekiri: vigane vorming") from None
    if not isinstance(data, list) or len(data) > 30:
        raise v.ValidationError("Kiirtööde nimekiri: lubatud kuni 30 kirjet")
    cleaned = []
    for item in data:
        if not isinstance(item, Mapping):
            raise v.ValidationError("Kiirtööde nimekiri: vigane kirje")
        cleaned.append(
            {
                "title": v.text(item.get("title"), "Töö nimetus", max_len=80, required=True),
                "price": v.money(item.get("price"), "Hind"),
            }
        )
    return json.dumps(cleaned, ensure_ascii=False, separators=(",", ":"))


def update_settings(conn: sqlite3.Connection, payload: Mapping[str, Any]) -> None:
    """Validate and store known settings; unknown keys are ignored (allow-list)."""
    changes: dict[str, str] = {}
    for key, label in (("service_name", "Teeninduse nimi"), ("owner_name", "Omaniku nimi"), ("worker_name", "Töötaja nimi")):
        if key in payload:
            changes[key] = v.text(payload[key], label, max_len=80, required=True)
    if "parts_site_name" in payload:
        changes["parts_site_name"] = v.text(payload["parts_site_name"], "Varuosade lehe nimi", max_len=80)
    if "parts_site_url" in payload:
        changes["parts_site_url"] = v.http_url(payload["parts_site_url"], "Varuosade lehe link", required=True)
    if "mnt_site_url" in payload:
        changes["mnt_site_url"] = v.http_url(payload["mnt_site_url"], "MNT lehe link")
    if "morning_shift_end" in payload:
        changes["morning_shift_end"] = v.hhmm(payload["morning_shift_end"], "Hommikuse vahetuse lõpp", default="17:00")
    if "worker_percent" in payload:
        changes["worker_percent"] = str(v.integer(payload["worker_percent"], "Töötaja osa (%)", min_value=0, max_value=100, required=True))
    if "quick_works" in payload:
        changes["quick_works"] = clean_quick_works(payload["quick_works"])

    new_pin = payload.get("owner_pin")
    if isinstance(new_pin, str) and new_pin.strip():  # empty means "leave unchanged"
        pin = v.pin_value(new_pin)
        if pin == config.DEFAULT_PIN:
            raise v.ValidationError(f"Vali mõni muu PIN kui vaikimisi {config.DEFAULT_PIN}")
        changes["owner_pin_hash"] = hash_pin(pin)
        changes["owner_pin_default"] = "0"

    for key, value in changes.items():
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
