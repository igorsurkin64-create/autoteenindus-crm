"""Clients and vehicles. One client can own several vehicles (matched by phone number)."""
from __future__ import annotations

import sqlite3
from typing import Any, Mapping

import validation as val
from services.common import (
    NotFound,
    fetch_orders,
    like_pattern,
    normalize_plate,
    phone_digits,
    photo_filenames,
    rows_to_dicts,
    update_row,
)


def search_clients(conn: sqlite3.Connection, query: str = "") -> list[dict[str, Any]]:
    q = val.text(query, "Otsing", max_len=60)
    sql = """
        SELECT c.*, COUNT(v.id) AS vehicles_count, GROUP_CONCAT(v.plate, ', ') AS plates
        FROM clients c LEFT JOIN vehicles v ON v.client_id = c.id
    """
    if q:
        like = like_pattern(q)
        rows = conn.execute(
            sql
            + """ WHERE UPPER(c.last_name) LIKE UPPER(?) ESCAPE '\\'
                     OR UPPER(c.first_name) LIKE UPPER(?) ESCAPE '\\'
                     OR c.phone LIKE ? ESCAPE '\\'
                  GROUP BY c.id ORDER BY c.id DESC LIMIT 20""",
            (like, like, like),
        ).fetchall()
    else:
        rows = conn.execute(sql + " GROUP BY c.id ORDER BY c.id DESC LIMIT 50").fetchall()
    return rows_to_dicts(rows)


def search_vehicles(conn: sqlite3.Connection, query: str = "") -> list[dict[str, Any]]:
    q = val.text(query, "Otsing", max_len=60)
    sql = """
        SELECT v.*, c.last_name, c.first_name, c.phone, c.notes AS client_notes,
               (SELECT COUNT(*) FROM vehicles v2 WHERE v2.client_id = c.id) AS client_vehicles_count,
               COUNT(o.id) AS orders_count,
               MAX(o.scheduled_date) AS last_visit_date
        FROM vehicles v
        JOIN clients c ON c.id = v.client_id
        LEFT JOIN orders o ON o.vehicle_id = v.id
    """
    tail = " GROUP BY v.id ORDER BY COALESCE(last_visit_date, v.created_at) DESC, v.id DESC LIMIT 200"
    if not q:
        return rows_to_dicts(conn.execute(sql + tail).fetchall())
    like = like_pattern(q)
    like_plate = like_pattern(normalize_plate(q))
    rows = conn.execute(
        sql
        + """ WHERE v.plate_normalized LIKE ? ESCAPE '\\'
                 OR UPPER(v.vin) LIKE UPPER(?) ESCAPE '\\'
                 OR UPPER(v.make_model) LIKE UPPER(?) ESCAPE '\\'
                 OR UPPER(c.last_name) LIKE UPPER(?) ESCAPE '\\'
                 OR UPPER(c.first_name) LIKE UPPER(?) ESCAPE '\\'
                 OR c.phone LIKE ? ESCAPE '\\'"""
        + tail,
        (like_plate, like, like, like, like, like),
    ).fetchall()
    return rows_to_dicts(rows)


def get_vehicle_detail(conn: sqlite3.Connection, vehicle_id: int) -> dict[str, Any]:
    row = conn.execute(
        """SELECT v.*, c.last_name, c.first_name, c.phone, c.notes AS client_notes
           FROM vehicles v JOIN clients c ON c.id = v.client_id WHERE v.id = ?""",
        (vehicle_id,),
    ).fetchone()
    if not row:
        raise NotFound("Autot")
    vehicle = dict(row)
    vehicle["orders"] = fetch_orders(
        conn, "WHERE o.vehicle_id = ?", (vehicle_id,), "o.scheduled_date DESC, o.scheduled_time DESC, o.id DESC"
    )
    others = conn.execute(
        "SELECT id, plate, make_model FROM vehicles WHERE client_id = ? AND id != ? ORDER BY id",
        (vehicle["client_id"], vehicle_id),
    ).fetchall()
    vehicle["other_vehicles"] = rows_to_dicts(others)
    return vehicle


# --- writes --------------------------------------------------------------------


def _client_fields(data: Mapping[str, Any]) -> dict[str, str]:
    """Validated client columns for the keys that are present in `data`."""
    fields: dict[str, str] = {}
    if "last_name" in data:
        fields["last_name"] = val.text(data["last_name"], "Perekonnanimi", max_len=60)
    if "first_name" in data:
        fields["first_name"] = val.text(data["first_name"], "Eesnimi", max_len=60)
    if "phone" in data:
        fields["phone"] = val.phone(data["phone"])
        fields["phone_digits"] = phone_digits(fields["phone"])
    if "client_notes" in data:
        fields["notes"] = val.text(data["client_notes"], "Kliendi märkused", max_len=500, multiline=True)
    return fields


def _vehicle_fields(data: Mapping[str, Any]) -> dict[str, str]:
    fields: dict[str, str] = {}
    if "plate" in data:
        fields["plate"] = val.plate(data["plate"])
        fields["plate_normalized"] = normalize_plate(fields["plate"])
    if "make_model" in data:
        fields["make_model"] = val.text(data["make_model"], "Mark / mudel", max_len=80)
    if "vin" in data:
        fields["vin"] = val.vin(data["vin"])
    if "notes" in data:
        fields["notes"] = val.text(data["notes"], "Märkused", max_len=500, multiline=True)
    if "next_visit_notes" in data:
        fields["next_visit_notes"] = val.text(data["next_visit_notes"], "Soovitused järgmiseks korraks", max_len=300)
    return fields


def ensure_vehicle(conn: sqlite3.Connection, data: Mapping[str, Any]) -> int:
    """Find the vehicle by plate or create it (and its client). Returns the vehicle id."""
    vehicle = _vehicle_fields(data)
    if "plate" not in vehicle:
        raise val.ValidationError("Auto registreerimisnumber on kohustuslik")
    client = _client_fields(data)

    existing = conn.execute(
        "SELECT id, client_id FROM vehicles WHERE plate_normalized = ?", (vehicle["plate_normalized"],)
    ).fetchone()
    if existing:  # returning customer: only fill in what the form actually provided
        update_row(conn, "clients", existing["client_id"], {k: x for k, x in client.items() if x})
        update_row(conn, "vehicles", existing["id"], {k: x for k, x in vehicle.items() if x and k not in ("plate", "plate_normalized")})
        return int(existing["id"])

    client_id = val.integer(data.get("client_id"), "Klient", min_value=1, max_value=2**31 - 1)
    if client_id is not None:
        if not conn.execute("SELECT 1 FROM clients WHERE id = ?", (client_id,)).fetchone():
            raise val.ValidationError("Klienti ei leitud")
    else:
        digits = client.get("phone_digits", "")
        if len(digits) >= 6:  # same phone number = same client
            match = conn.execute("SELECT id FROM clients WHERE phone_digits = ? ORDER BY id LIMIT 1", (digits,)).fetchone()
            client_id = int(match["id"]) if match else None
    if client_id is None:
        cursor = conn.execute(
            "INSERT INTO clients (last_name, first_name, phone, phone_digits, notes) VALUES (?, ?, ?, ?, ?)",
            (
                client.get("last_name", ""),
                client.get("first_name", ""),
                client.get("phone", ""),
                client.get("phone_digits", ""),
                client.get("notes", ""),
            ),
        )
        client_id = int(cursor.lastrowid)

    cursor = conn.execute(
        """INSERT INTO vehicles (client_id, plate, plate_normalized, make_model, vin, notes, next_visit_notes)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            client_id,
            vehicle["plate"],
            vehicle["plate_normalized"],
            vehicle.get("make_model", ""),
            vehicle.get("vin", ""),
            vehicle.get("notes", ""),
            vehicle.get("next_visit_notes", ""),
        ),
    )
    return int(cursor.lastrowid)


def update_vehicle(conn: sqlite3.Connection, vehicle_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    row = conn.execute("SELECT id, client_id FROM vehicles WHERE id = ?", (vehicle_id,)).fetchone()
    if not row:
        raise NotFound("Autot")
    vehicle = _vehicle_fields(data)
    if "plate_normalized" in vehicle:
        clash = conn.execute(
            "SELECT 1 FROM vehicles WHERE plate_normalized = ? AND id != ?", (vehicle["plate_normalized"], vehicle_id)
        ).fetchone()
        if clash:
            raise val.ValidationError("Sellise numbriga auto on juba andmebaasis")
    update_row(conn, "vehicles", vehicle_id, vehicle)
    update_row(conn, "clients", row["client_id"], _client_fields(data))  # partial payloads never blank other fields
    return get_vehicle_detail(conn, vehicle_id)


def delete_vehicle(conn: sqlite3.Connection, vehicle_id: int) -> list[str]:
    """Delete a vehicle with its history. Returns photo filenames to remove from disk."""
    row = conn.execute("SELECT client_id FROM vehicles WHERE id = ?", (vehicle_id,)).fetchone()
    if not row:
        raise NotFound("Autot")
    files = photo_filenames(conn, "WHERE o.vehicle_id = ?", (vehicle_id,))
    conn.execute("DELETE FROM vehicles WHERE id = ?", (vehicle_id,))
    conn.execute(
        "DELETE FROM clients WHERE id = ? AND NOT EXISTS (SELECT 1 FROM vehicles WHERE client_id = clients.id)",
        (row["client_id"],),
    )
    return files
