"""Orders with their works, parts and photos, plus the atomic checkout operation."""
from __future__ import annotations

import sqlite3
from typing import Any, Mapping

import validation as val
from services import catalog
from services.common import (
    NotFound,
    ORDER_STATUSES,
    PART_STATUSES,
    PAYMENT_METHODS,
    PAYMENT_STATUSES,
    ROLES,
    fetch_orders,
    photo_filenames,
    rows_to_dicts,
    touch_order,
    update_row,
)

MAX_WORKS_ON_CREATE = 20
_TRUTHY = (True, 1, "1", "true")


def _flag(value: Any) -> int:
    return 1 if value in _TRUTHY else 0


# --- orders --------------------------------------------------------------------


def get_order(conn: sqlite3.Connection, order_id: int) -> dict[str, Any]:
    found = fetch_orders(conn, "WHERE o.id = ?", (order_id,))
    if not found:
        raise NotFound("Tellimust")
    return found[0]


def require_order(conn: sqlite3.Connection, order_id: int) -> None:
    if not conn.execute("SELECT 1 FROM orders WHERE id = ?", (order_id,)).fetchone():
        raise NotFound("Tellimust")


def _ensure_lift_free(conn: sqlite3.Connection, *, exclude_order_id: int | None = None) -> None:
    """There is only one lift in the garage: block putting a second car on it."""
    if exclude_order_id is None:
        busy = conn.execute(
            "SELECT v.plate FROM orders o JOIN vehicles v ON v.id = o.vehicle_id WHERE o.status = 'on_lift' LIMIT 1"
        ).fetchone()
    else:
        busy = conn.execute(
            "SELECT v.plate FROM orders o JOIN vehicles v ON v.id = o.vehicle_id WHERE o.status = 'on_lift' AND o.id != ? LIMIT 1",
            (exclude_order_id,),
        ).fetchone()
    if busy:
        raise val.ValidationError(
            f'Tõstukil on juba auto {busy["plate"]}! Võta see enne tõstukilt maha ("Pausile" või "Valmis").'
        )


def list_orders(
    conn: sqlite3.Connection,
    *,
    date: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    for column_sql, value, label in (
        ("o.scheduled_date = ?", date, "Kuupäev"),
        ("o.scheduled_date >= ?", date_from, "Alates"),
        ("o.scheduled_date <= ?", date_to, "Kuni"),
    ):
        cleaned = val.iso_date(value, label, required=False) if value else ""
        if cleaned:
            clauses.append(column_sql)
            params.append(cleaned)
    state = val.choice(status or "all", ("all", "active", "unpaid", *ORDER_STATUSES), "Staatus")
    if state == "active":
        clauses.append("o.status != 'completed'")
    elif state == "unpaid":
        clauses.append("o.status = 'completed' AND o.payment_status = 'unpaid'")
    elif state != "all":
        clauses.append("o.status = ?")
        params.append(state)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return fetch_orders(conn, where, params, "o.scheduled_date ASC, o.scheduled_time ASC, o.id DESC")


def _order_fields(data: Mapping[str, Any], current: Mapping[str, Any] | None = None) -> dict[str, Any]:
    cur = current or {}

    def pick(key: str, fallback: Any) -> Any:
        return data[key] if key in data else cur.get(key, fallback)

    role = val.choice(pick("master_role", "worker"), ROLES, "Teostaja")
    fields = {
        "scheduled_date": val.iso_date(pick("scheduled_date", ""), "Kuupäev"),
        "scheduled_time": val.hhmm(pick("scheduled_time", "09:00"), "Kellaaeg"),
        "duration_hours": val.integer(pick("duration_hours", 1) or 1, "Kestus (tunnid)", min_value=1, max_value=12, required=True),
        "master_role": role,
        "shift_type": role,  # legacy column, always mirrors the master
        "status": val.choice(pick("status", "scheduled"), ORDER_STATUSES, "Staatus"),
        "mileage": val.integer(pick("mileage", None), "Läbisõit", min_value=0, max_value=3_000_000),
        "complaint": val.text(pick("complaint", ""), "Kirjeldus", max_len=1000, multiline=True),
        "notes": val.text(pick("notes", ""), "Märkused", max_len=1000, multiline=True),
    }
    method = val.choice(pick("payment_method", ""), ("", *PAYMENT_METHODS), "Makseviis")
    if "payment_status" in data:
        payment_status = val.choice(data["payment_status"], PAYMENT_STATUSES, "Makse staatus")
    elif "payment_method" in data:
        payment_status = "unpaid" if method == "debt" else "paid"
    else:
        payment_status = cur.get("payment_status", "paid")
    fields["payment_method"] = method
    fields["payment_status"] = payment_status
    return fields


def create_order(conn: sqlite3.Connection, data: Mapping[str, Any]) -> dict[str, Any]:
    """Create an order (and the vehicle/client if new) together with its initial works, atomically."""
    vehicle_id = val.integer(data.get("vehicle_id"), "Auto", min_value=1, max_value=2**31 - 1)
    if vehicle_id is not None:
        if not conn.execute("SELECT 1 FROM vehicles WHERE id = ?", (vehicle_id,)).fetchone():
            raise NotFound("Autot")
    else:
        vehicle_id = catalog.ensure_vehicle(conn, data)

    fields = _order_fields(data)
    if fields["status"] == "on_lift":
        _ensure_lift_free(conn)
    works = data.get("works", [])
    if not isinstance(works, list) or len(works) > MAX_WORKS_ON_CREATE:
        raise val.ValidationError(f"Töid võib korraga lisada kuni {MAX_WORKS_ON_CREATE}")

    cursor = conn.execute(
        """INSERT INTO orders (vehicle_id, scheduled_date, scheduled_time, duration_hours, shift_type, master_role,
                               status, mileage, complaint, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            vehicle_id,
            fields["scheduled_date"],
            fields["scheduled_time"],
            fields["duration_hours"],
            fields["shift_type"],
            fields["master_role"],
            fields["status"],
            fields["mileage"],
            fields["complaint"],
            fields["notes"],
        ),
    )
    order_id = int(cursor.lastrowid)
    for item in works:
        if not isinstance(item, Mapping):
            raise val.ValidationError("Töö: vigane kirje")
        _insert_work(conn, order_id, item, default_role=fields["master_role"])
    return get_order(conn, order_id)


def update_order(conn: sqlite3.Connection, order_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if not row:
        raise NotFound("Tellimust")
    fields = _order_fields(data, dict(row))
    if fields["status"] == "on_lift" and row["status"] != "on_lift":
        _ensure_lift_free(conn, exclude_order_id=order_id)
    update_row(conn, "orders", order_id, fields)
    touch_order(conn, order_id)
    if "next_visit_notes" in data:
        notes = val.text(data["next_visit_notes"], "Soovitused järgmiseks korraks", max_len=300)
        conn.execute("UPDATE vehicles SET next_visit_notes = ? WHERE id = ?", (notes, row["vehicle_id"]))
    return get_order(conn, order_id)


def delete_order(conn: sqlite3.Connection, order_id: int) -> list[str]:
    require_order(conn, order_id)
    files = photo_filenames(conn, "WHERE o.id = ?", (order_id,))
    conn.execute("DELETE FROM orders WHERE id = ?", (order_id,))
    return files


def checkout_order(conn: sqlite3.Connection, order_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    """Issue the car: adjust the works total, set the payment and close the order in ONE transaction."""
    row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if not row:
        raise NotFound("Tellimust")
    if row["status"] == "completed" and row["payment_status"] == "paid":
        raise val.ValidationError("Tellimus on juba väljastatud ja makstud")

    target = val.money(data.get("works_amount"), "Tööde summa", default=None)
    method = val.choice(data.get("payment_method"), PAYMENT_METHODS, "Makseviis")
    role = val.choice(data.get("master_role", row["master_role"]), ROLES, "Teostaja")
    title = val.text(data.get("adjustment_title"), "Korrektuuri nimetus", max_len=120) or "Korrektuur"

    current = conn.execute("SELECT COALESCE(SUM(price), 0) AS total FROM order_works WHERE order_id = ?", (order_id,)).fetchone()["total"]
    difference = round(target - current, 2)
    if abs(difference) >= 0.01:
        _insert_work(conn, order_id, {"title": title, "price": difference, "master_role": role, "done": True})

    update_row(
        conn,
        "orders",
        order_id,
        {
            "status": "completed",
            "payment_method": method,
            "payment_status": "unpaid" if method == "debt" else "paid",
        },
    )
    touch_order(conn, order_id)
    return get_order(conn, order_id)


# --- works -----------------------------------------------------------------------


def _insert_work(conn: sqlite3.Connection, order_id: int, data: Mapping[str, Any], default_role: str = "worker") -> dict[str, Any]:
    cursor = conn.execute(
        "INSERT INTO order_works (order_id, title, price, master_role, done) VALUES (?, ?, ?, ?, ?)",
        (
            order_id,
            val.text(data.get("title"), "Töö nimetus", max_len=120, required=True),
            val.money(data.get("price"), "Hind", allow_negative=True),  # negative = discount/correction
            val.choice(data.get("master_role", default_role), ROLES, "Teostaja"),
            _flag(data.get("done")),
        ),
    )
    return dict(conn.execute("SELECT * FROM order_works WHERE id = ?", (cursor.lastrowid,)).fetchone())


def add_work(conn: sqlite3.Connection, order_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    require_order(conn, order_id)
    work = _insert_work(conn, order_id, data)
    touch_order(conn, order_id)
    return work


def update_work(conn: sqlite3.Connection, work_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM order_works WHERE id = ?", (work_id,)).fetchone()
    if not row:
        raise NotFound("Tööd")
    fields: dict[str, Any] = {}
    if "title" in data:
        fields["title"] = val.text(data["title"], "Töö nimetus", max_len=120, required=True)
    if "price" in data:
        fields["price"] = val.money(data["price"], "Hind", allow_negative=True)
    if "master_role" in data:
        fields["master_role"] = val.choice(data["master_role"], ROLES, "Teostaja")
    if "done" in data:
        fields["done"] = _flag(data["done"])
    update_row(conn, "order_works", work_id, fields)
    return dict(conn.execute("SELECT * FROM order_works WHERE id = ?", (work_id,)).fetchone())


def delete_work(conn: sqlite3.Connection, work_id: int) -> None:
    if conn.execute("DELETE FROM order_works WHERE id = ?", (work_id,)).rowcount == 0:
        raise NotFound("Tööd")


# --- parts -------------------------------------------------------------------------


def _part_fields(data: Mapping[str, Any], current: Mapping[str, Any] | None = None) -> dict[str, Any]:
    cur = current or {}

    def pick(key: str, fallback: Any) -> Any:
        return data[key] if key in data else cur.get(key, fallback)

    quantity = pick("qty", 1)
    if quantity is None or quantity == "":  # an empty field means "one"; an explicit 0 is an error
        quantity = 1
    return {
        "name": val.text(pick("name", ""), "Detaili nimetus", max_len=120, required=True),
        "article": val.text(pick("article", ""), "Tootekood", max_len=60),
        "qty": val.integer(quantity, "Kogus", min_value=1, max_value=1000, required=True),
        "cost_price": val.money(pick("cost_price", 0), "Ostuhind"),
        "sell_price": val.money(pick("sell_price", 0), "Müügihind"),
        "status": val.choice(pick("status", "to_order"), PART_STATUSES, "Staatus"),
        "supplier_url": val.http_url(pick("supplier_url", ""), "Tarnija link"),
    }


def add_part(conn: sqlite3.Connection, order_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    require_order(conn, order_id)
    f = _part_fields(data)
    cursor = conn.execute(
        """INSERT INTO order_parts (order_id, name, article, qty, cost_price, sell_price, status, supplier_url)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (order_id, f["name"], f["article"], f["qty"], f["cost_price"], f["sell_price"], f["status"], f["supplier_url"]),
    )
    touch_order(conn, order_id)
    return dict(conn.execute("SELECT * FROM order_parts WHERE id = ?", (cursor.lastrowid,)).fetchone())


def update_part(conn: sqlite3.Connection, part_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM order_parts WHERE id = ?", (part_id,)).fetchone()
    if not row:
        raise NotFound("Detaili")
    update_row(conn, "order_parts", part_id, _part_fields(data, dict(row)))
    return dict(conn.execute("SELECT * FROM order_parts WHERE id = ?", (part_id,)).fetchone())


def delete_part(conn: sqlite3.Connection, part_id: int) -> None:
    if conn.execute("DELETE FROM order_parts WHERE id = ?", (part_id,)).rowcount == 0:
        raise NotFound("Detaili")


def list_parts(conn: sqlite3.Connection, *, status: str | None = None, only_active: bool = True) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if only_active:
        clauses.append("o.status != 'completed'")
    state = val.choice(status or "all", ("all", *PART_STATUSES), "Staatus")
    if state != "all":
        clauses.append("p.status = ?")
        params.append(state)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""SELECT p.*, o.scheduled_date, o.status AS order_status,
                   v.id AS vehicle_id, v.plate, v.make_model, v.vin, c.last_name, c.first_name
            FROM order_parts p
            JOIN orders o ON o.id = p.order_id
            JOIN vehicles v ON v.id = o.vehicle_id
            JOIN clients c ON c.id = v.client_id
            {where}
            ORDER BY CASE p.status WHEN 'to_order' THEN 1 WHEN 'ordered' THEN 2 WHEN 'arrived' THEN 3 ELSE 4 END,
                     o.scheduled_date ASC, p.id DESC""",
        params,
    ).fetchall()
    return rows_to_dicts(rows)


# --- photos --------------------------------------------------------------------------


def add_photo(conn: sqlite3.Connection, order_id: int, filename: str, caption: str = "") -> dict[str, Any]:
    require_order(conn, order_id)
    cursor = conn.execute(
        "INSERT INTO order_photos (order_id, filename, caption) VALUES (?, ?, ?)",
        (order_id, filename, val.text(caption, "Pealkiri", max_len=120)),
    )
    return dict(conn.execute("SELECT * FROM order_photos WHERE id = ?", (cursor.lastrowid,)).fetchone())


def delete_photo(conn: sqlite3.Connection, photo_id: int) -> str:
    row = conn.execute("SELECT filename FROM order_photos WHERE id = ?", (photo_id,)).fetchone()
    if not row:
        raise NotFound("Fotot")
    conn.execute("DELETE FROM order_photos WHERE id = ?", (photo_id,))
    return str(row["filename"])


def reset_all_data(conn: sqlite3.Connection) -> list[str]:
    """Wipe every order, vehicle and client (settings stay). Returns photo files to delete."""
    files = photo_filenames(conn)
    for table in ("order_photos", "order_parts", "order_works", "orders", "vehicles", "clients"):
        conn.execute(f"DELETE FROM {table}")  # constants only
    return files
