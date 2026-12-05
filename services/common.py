"""Shared helpers, constants and order queries used across the service modules."""
from __future__ import annotations

import re
import sqlite3
from typing import Any, Iterator, Mapping, Sequence

ROLES = ("worker", "owner")
ORDER_STATUSES = ("scheduled", "on_lift", "paused", "waiting_parts", "ready", "completed")
PART_STATUSES = ("to_order", "ordered", "arrived", "installed")
PAYMENT_METHODS = ("cash", "card", "transfer", "debt")
PAYMENT_STATUSES = ("paid", "unpaid")


class NotFound(LookupError):
    """The requested record does not exist."""

    def __init__(self, what: str = "Kirjet") -> None:
        super().__init__(f"{what} ei leitud")


def rows_to_dicts(rows: Sequence[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


def normalize_plate(plate: str) -> str:
    return "".join(plate.upper().split())


def phone_digits(phone: str) -> str:
    return "".join(ch for ch in phone if ch.isdigit())


def like_pattern(query: str) -> str:
    """Escape LIKE wildcards in user input (use with `ESCAPE '\\'`)."""
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def chunked(items: Sequence[Any], size: int = 500) -> Iterator[Sequence[Any]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


_IDENTIFIER = re.compile(r"^[a-z_]+$")


def update_row(conn: sqlite3.Connection, table: str, row_id: int, fields: Mapping[str, Any]) -> None:
    """UPDATE selected columns. Table/column names come from code, never from user input."""
    if not fields:
        return
    for name in (table, *fields):
        if not _IDENTIFIER.match(name):
            raise ValueError(f"unsafe identifier: {name!r}")
    assignments = ", ".join(f"{column} = ?" for column in fields)
    conn.execute(f"UPDATE {table} SET {assignments} WHERE id = ?", (*fields.values(), row_id))


def touch_order(conn: sqlite3.Connection, order_id: int) -> None:
    conn.execute("UPDATE orders SET updated_at = datetime('now', 'localtime') WHERE id = ?", (order_id,))


def photo_filenames(conn: sqlite3.Connection, where: str = "", params: Sequence[Any] = ()) -> list[str]:
    """Filenames of uploaded photos (so files can be removed after rows are deleted)."""
    sql = "SELECT p.filename FROM order_photos p JOIN orders o ON o.id = p.order_id " + where
    return [row["filename"] for row in conn.execute(sql, params)]


# --- orders -------------------------------------------------------------------

ORDER_SELECT = """
    SELECT o.*, v.plate, v.make_model, v.vin, v.next_visit_notes,
           c.id AS client_id, c.last_name, c.first_name, c.phone
    FROM orders o
    JOIN vehicles v ON v.id = o.vehicle_id
    JOIN clients c ON c.id = v.client_id
"""


def enrich_orders(conn: sqlite3.Connection, orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Attach works, parts, photos and money totals to each order."""
    if not orders:
        return orders
    ids = [order["id"] for order in orders]
    works: dict[int, list[dict[str, Any]]] = {i: [] for i in ids}
    parts: dict[int, list[dict[str, Any]]] = {i: [] for i in ids}
    photos: dict[int, list[dict[str, Any]]] = {i: [] for i in ids}
    for chunk in chunked(ids):
        marks = ",".join("?" * len(chunk))
        for row in conn.execute(f"SELECT * FROM order_works WHERE order_id IN ({marks}) ORDER BY id", chunk):
            works[row["order_id"]].append(dict(row))
        for row in conn.execute(f"SELECT * FROM order_parts WHERE order_id IN ({marks}) ORDER BY id", chunk):
            parts[row["order_id"]].append(dict(row))
        for row in conn.execute(f"SELECT * FROM order_photos WHERE order_id IN ({marks}) ORDER BY id DESC", chunk):
            photos[row["order_id"]].append(dict(row))

    for order in orders:
        order_works, order_parts = works[order["id"]], parts[order["id"]]
        works_total = sum(w["price"] for w in order_works)
        sell_total = sum(p["sell_price"] * p["qty"] for p in order_parts)
        cost_total = sum(p["cost_price"] * p["qty"] for p in order_parts)
        order["works"], order["parts"], order["photos"] = order_works, order_parts, photos[order["id"]]
        order["works_total"] = round(works_total, 2)
        order["parts_sell_total"] = round(sell_total, 2)
        order["parts_cost_total"] = round(cost_total, 2)
        order["grand_total"] = round(works_total + sell_total, 2)
    return orders


def fetch_orders(
    conn: sqlite3.Connection, where: str = "", params: Sequence[Any] = (), order_by: str = "o.id"
) -> list[dict[str, Any]]:
    rows = conn.execute(f"{ORDER_SELECT} {where} ORDER BY {order_by}", params).fetchall()  # clauses come from code
    return enrich_orders(conn, rows_to_dicts(rows))
