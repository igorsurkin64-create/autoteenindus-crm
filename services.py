import sqlite3
from pathlib import Path
from typing import Any

from db import DEFAULT_DB_PATH, get_connection, normalize_plate, rows_to_dicts


VALID_ORDER_STATUSES = {"scheduled", "on_lift", "waiting_parts", "ready", "completed"}
VALID_PART_STATUSES = {"to_order", "ordered", "arrived", "installed"}
VALID_ROLES = {"worker", "owner"}


def _enrich_orders(conn: sqlite3.Connection, orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not orders:
        return []
    order_ids = [o["id"] for o in orders]
    placeholders = ",".join("?" for _ in order_ids)

    works_rows = conn.execute(
        f"SELECT * FROM order_works WHERE order_id IN ({placeholders}) ORDER BY id ASC",
        order_ids,
    ).fetchall()
    parts_rows = conn.execute(
        f"SELECT * FROM order_parts WHERE order_id IN ({placeholders}) ORDER BY id ASC",
        order_ids,
    ).fetchall()
    photos_rows = conn.execute(
        f"SELECT * FROM order_photos WHERE order_id IN ({placeholders}) ORDER BY id DESC",
        order_ids,
    ).fetchall()

    works_by_order: dict[int, list[dict[str, Any]]] = {oid: [] for oid in order_ids}
    for w in works_rows:
        works_by_order[w["order_id"]].append(dict(w))

    parts_by_order: dict[int, list[dict[str, Any]]] = {oid: [] for oid in order_ids}
    for p in parts_rows:
        parts_by_order[p["order_id"]].append(dict(p))

    photos_by_order: dict[int, list[dict[str, Any]]] = {oid: [] for oid in order_ids}
    for ph in photos_rows:
        photos_by_order[ph["order_id"]].append(dict(ph))

    for order in orders:
        works = works_by_order.get(order["id"], [])
        parts = parts_by_order.get(order["id"], [])
        photos = photos_by_order.get(order["id"], [])
        works_total = sum(float(w["price"]) for w in works)
        parts_sell_total = sum(float(p["sell_price"]) * int(p["qty"]) for p in parts)
        parts_cost_total = sum(float(p["cost_price"]) * int(p["qty"]) for p in parts)
        order["works"] = works
        order["parts"] = parts
        order["photos"] = photos
        order["works_total"] = round(works_total, 2)
        order["parts_sell_total"] = round(parts_sell_total, 2)
        order["parts_cost_total"] = round(parts_cost_total, 2)
        order["grand_total"] = round(works_total + parts_sell_total, 2)
    return orders


def get_settings(db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, str]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {r["key"]: r["value"] for r in rows}
    finally:
        conn.close()


def update_settings(payload: dict[str, Any], db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, str]:
    conn = get_connection(db_path)
    try:
        for key, value in payload.items():
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (str(key), str(value)),
            )
        conn.commit()
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {r["key"]: r["value"] for r in rows}
    finally:
        conn.close()


def search_clients(query: str = "", db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        q = query.strip()
        sql = """
            SELECT
                c.*,
                COUNT(v.id) AS vehicles_count,
                GROUP_CONCAT(v.plate, ', ') AS plates
            FROM clients c
            LEFT JOIN vehicles v ON v.client_id = c.id
        """
        if q:
            like = f"%{q}%"
            rows = conn.execute(
                sql
                + """
                WHERE UPPER(c.last_name) LIKE UPPER(?)
                   OR UPPER(c.first_name) LIKE UPPER(?)
                   OR c.phone LIKE ?
                GROUP BY c.id
                ORDER BY c.id DESC
                LIMIT 20
                """,
                (like, like, like),
            ).fetchall()
        else:
            rows = conn.execute(sql + " GROUP BY c.id ORDER BY c.id DESC LIMIT 50").fetchall()
        return rows_to_dicts(rows)
    finally:
        conn.close()


def search_vehicles(query: str = "", db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        q = query.strip()
        q_plate = normalize_plate(q)
        base_sql = """
            SELECT
                v.*,
                c.last_name,
                c.first_name,
                c.phone,
                c.notes AS client_notes,
                (SELECT COUNT(*) FROM vehicles v2 WHERE v2.client_id = c.id) AS client_vehicles_count,
                COUNT(o.id) AS orders_count,
                MAX(o.scheduled_date) AS last_visit_date
            FROM vehicles v
            JOIN clients c ON c.id = v.client_id
            LEFT JOIN orders o ON o.vehicle_id = v.id
        """
        if q:
            like = f"%{q}%"
            like_plate = f"%{q_plate}%"
            rows = conn.execute(
                base_sql
                + """
                WHERE v.plate_normalized LIKE ?
                   OR UPPER(v.vin) LIKE UPPER(?)
                   OR UPPER(v.make_model) LIKE UPPER(?)
                   OR UPPER(c.last_name) LIKE UPPER(?)
                   OR UPPER(c.first_name) LIKE UPPER(?)
                   OR c.phone LIKE ?
                GROUP BY v.id
                ORDER BY COALESCE(last_visit_date, v.created_at) DESC, v.id DESC
                """,
                (like_plate, like, like, like, like, like),
            ).fetchall()
        else:
            rows = conn.execute(
                base_sql
                + """
                GROUP BY v.id
                ORDER BY COALESCE(last_visit_date, v.created_at) DESC, v.id DESC
                """
            ).fetchall()
        return rows_to_dicts(rows)
    finally:
        conn.close()


def get_vehicle_detail(vehicle_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            """
            SELECT v.*, c.last_name, c.first_name, c.phone, c.notes AS client_notes
            FROM vehicles v
            JOIN clients c ON c.id = v.client_id
            WHERE v.id = ?
            """,
            (vehicle_id,),
        ).fetchone()
        if not row:
            return None
        vehicle = dict(row)
        order_rows = conn.execute(
            """
            SELECT o.*, v.plate, v.make_model, v.vin,
                   c.last_name, c.first_name, c.phone
            FROM orders o
            JOIN vehicles v ON v.id = o.vehicle_id
            JOIN clients c ON c.id = v.client_id
            WHERE o.vehicle_id = ?
            ORDER BY o.scheduled_date DESC, o.scheduled_time DESC, o.id DESC
            """,
            (vehicle_id,),
        ).fetchall()
        vehicle["orders"] = _enrich_orders(conn, rows_to_dicts(order_rows))
        other_rows = conn.execute(
            "SELECT id, plate, make_model FROM vehicles WHERE client_id = ? AND id != ? ORDER BY id ASC",
            (vehicle["client_id"], vehicle_id),
        ).fetchall()
        vehicle["other_vehicles"] = rows_to_dicts(other_rows)
        return vehicle
    finally:
        conn.close()


def upsert_vehicle_and_client(
    conn: sqlite3.Connection,
    data: dict[str, Any],
) -> int:
    plate_raw = str(data.get("plate", "")).strip().upper()
    if not plate_raw:
        raise ValueError("Auto registreerimisnumber on kohustuslik")
    plate_norm = normalize_plate(plate_raw)

    existing = conn.execute(
        "SELECT id, client_id FROM vehicles WHERE plate_normalized = ?",
        (plate_norm,),
    ).fetchone()

    last_name = str(data.get("last_name", "")).strip()
    first_name = str(data.get("first_name", "")).strip()
    phone = str(data.get("phone", "")).strip()
    make_model = str(data.get("make_model", "")).strip()
    vin = str(data.get("vin", "")).strip().upper()

    if existing:
        vehicle_id = existing["id"]
        client_id = existing["client_id"]
        if any([last_name, first_name, phone]):
            conn.execute(
                """
                UPDATE clients
                SET last_name = CASE WHEN ? != '' THEN ? ELSE last_name END,
                    first_name = CASE WHEN ? != '' THEN ? ELSE first_name END,
                    phone = CASE WHEN ? != '' THEN ? ELSE phone END
                WHERE id = ?
                """,
                (last_name, last_name, first_name, first_name, phone, phone, client_id),
            )
        if any([make_model, vin]):
            conn.execute(
                """
                UPDATE vehicles
                SET make_model = CASE WHEN ? != '' THEN ? ELSE make_model END,
                    vin = CASE WHEN ? != '' THEN ? ELSE vin END
                WHERE id = ?
                """,
                (make_model, make_model, vin, vin, vehicle_id),
            )
        return vehicle_id

    client_id_raw = data.get("client_id")
    client_id: int | None = int(client_id_raw) if str(client_id_raw or "").strip().isdigit() else None

    if not client_id and phone:
        norm_phone = "".join(ch for ch in phone if ch.isdigit())
        if len(norm_phone) >= 6:
            all_clients = conn.execute("SELECT id, phone FROM clients WHERE phone != ''").fetchall()
            for cl in all_clients:
                cl_digits = "".join(ch for ch in str(cl["phone"]) if ch.isdigit())
                if cl_digits and cl_digits == norm_phone:
                    client_id = int(cl["id"])
                    break

    if not client_id:
        cur_client = conn.execute(
            "INSERT INTO clients (last_name, first_name, phone, notes) VALUES (?, ?, ?, ?)",
            (last_name, first_name, phone, str(data.get("client_notes", "")).strip()),
        )
        client_id = int(cur_client.lastrowid)

    cur_vehicle = conn.execute(
        """
        INSERT INTO vehicles (client_id, plate, plate_normalized, make_model, vin, notes)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            client_id,
            plate_raw,
            plate_norm,
            make_model,
            vin,
            str(data.get("vehicle_notes", "")).strip(),
        ),
    )
    return int(cur_vehicle.lastrowid)


def update_vehicle(vehicle_id: int, data: dict[str, Any], db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM vehicles WHERE id = ?", (vehicle_id,)).fetchone()
        if not row:
            return None
        plate_raw = str(data.get("plate", row["plate"])).strip().upper()
        if not plate_raw:
            raise ValueError("Registreerimisnumber ei tohi olla tühi")
        plate_norm = normalize_plate(plate_raw)

        conflict = conn.execute(
            "SELECT id FROM vehicles WHERE plate_normalized = ? AND id != ?",
            (plate_norm, vehicle_id),
        ).fetchone()
        if conflict:
            raise ValueError("Sellise numbriga auto on juba andmebaasis")

        conn.execute(
            """
            UPDATE vehicles
            SET plate = ?, plate_normalized = ?, make_model = ?, vin = ?, notes = ?, next_visit_notes = ?
            WHERE id = ?
            """,
            (
                plate_raw,
                plate_norm,
                str(data.get("make_model", row["make_model"])).strip(),
                str(data.get("vin", row["vin"])).strip().upper(),
                str(data.get("notes", row["notes"])).strip(),
                str(data.get("next_visit_notes", row["next_visit_notes"])).strip(),
                vehicle_id,
            ),
        )
        conn.execute(
            """
            UPDATE clients
            SET last_name = ?, first_name = ?, phone = ?, notes = ?
            WHERE id = ?
            """,
            (
                str(data.get("last_name", "")).strip(),
                str(data.get("first_name", "")).strip(),
                str(data.get("phone", "")).strip(),
                str(data.get("client_notes", "")).strip(),
                row["client_id"],
            ),
        )
        conn.commit()
    finally:
        conn.close()
    return get_vehicle_detail(vehicle_id, db_path)


def delete_vehicle(vehicle_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> bool:
    conn = get_connection(db_path)
    try:
        cur = conn.execute("DELETE FROM vehicles WHERE id = ?", (vehicle_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def list_orders(
    date: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    status: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        clauses: list[str] = []
        params: list[Any] = []
        if date:
            clauses.append("o.scheduled_date = ?")
            params.append(date)
        if date_from:
            clauses.append("o.scheduled_date >= ?")
            params.append(date_from)
        if date_to:
            clauses.append("o.scheduled_date <= ?")
            params.append(date_to)
        if status and status != "all":
            if status == "active":
                clauses.append("o.status != 'completed'")
            elif status == "unpaid":
                clauses.append("o.status = 'completed' AND o.payment_status = 'unpaid'")
            else:
                clauses.append("o.status = ?")
                params.append(status)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = conn.execute(
            f"""
            SELECT o.*, v.plate, v.make_model, v.vin, v.next_visit_notes,
                   c.id AS client_id, c.last_name, c.first_name, c.phone
            FROM orders o
            JOIN vehicles v ON v.id = o.vehicle_id
            JOIN clients c ON c.id = v.client_id
            {where_sql}
            ORDER BY o.scheduled_date ASC, o.scheduled_time ASC, o.id DESC
            """,
            params,
        ).fetchall()
        return _enrich_orders(conn, rows_to_dicts(rows))
    finally:
        conn.close()


def get_order(order_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            """
            SELECT o.*, v.plate, v.make_model, v.vin, v.next_visit_notes,
                   c.id AS client_id, c.last_name, c.first_name, c.phone
            FROM orders o
            JOIN vehicles v ON v.id = o.vehicle_id
            JOIN clients c ON c.id = v.client_id
            WHERE o.id = ?
            """,
            (order_id,),
        ).fetchone()
        if not row:
            return None
        return _enrich_orders(conn, [dict(row)])[0]
    finally:
        conn.close()


def create_order(data: dict[str, Any], db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any]:
    conn = get_connection(db_path)
    try:
        vehicle_id = data.get("vehicle_id")
        if vehicle_id:
            vehicle_id = int(vehicle_id)
        else:
            vehicle_id = upsert_vehicle_and_client(conn, data)

        scheduled_date = str(data.get("scheduled_date", "")).strip()
        if not scheduled_date:
            raise ValueError("Kuupäev on kohustuslik")
        scheduled_time = str(data.get("scheduled_time", "09:00")).strip() or "09:00"
        master_role = str(data.get("master_role", "worker")).strip()
        if master_role not in VALID_ROLES:
            master_role = "worker"
        shift_type = str(data.get("shift_type", master_role)).strip()
        if shift_type not in VALID_ROLES:
            shift_type = master_role
        status = str(data.get("status", "scheduled")).strip()
        if status not in VALID_ORDER_STATUSES:
            status = "scheduled"
        mileage_raw = data.get("mileage")
        mileage = int(mileage_raw) if str(mileage_raw or "").strip().isdigit() else None

        cur = conn.execute(
            """
            INSERT INTO orders (
                vehicle_id, scheduled_date, scheduled_time,
                shift_type, master_role, status, mileage, complaint, notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                vehicle_id,
                scheduled_date,
                scheduled_time,
                shift_type,
                master_role,
                status,
                mileage,
                str(data.get("complaint", "")).strip(),
                str(data.get("notes", "")).strip(),
            ),
        )
        order_id = int(cur.lastrowid)
        conn.commit()
    finally:
        conn.close()
    created = get_order(order_id, db_path)
    assert created is not None
    return created


def update_order(order_id: int, data: dict[str, Any], db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not row:
            return None

        status = str(data.get("status", row["status"])).strip()
        if status not in VALID_ORDER_STATUSES:
            raise ValueError("Vigane tellimuse staatus")
        master_role = str(data.get("master_role", row["master_role"])).strip()
        if master_role not in VALID_ROLES:
            raise ValueError("Vigane teostaja")
        shift_type = str(data.get("shift_type", row["shift_type"])).strip()
        if shift_type not in VALID_ROLES:
            shift_type = master_role
        if "mileage" in data:
            m_raw = str(data["mileage"] or "").strip()
            mileage = int(m_raw) if m_raw.isdigit() else None
        else:
            mileage = row["mileage"]

        payment_method = str(data.get("payment_method", row["payment_method"])).strip()
        if "payment_status" in data:
            payment_status = str(data["payment_status"]).strip()
        elif "payment_method" in data:
            payment_status = "unpaid" if payment_method == "debt" else "paid"
        else:
            payment_status = row["payment_status"]

        conn.execute(
            """
            UPDATE orders
            SET scheduled_date = ?,
                scheduled_time = ?,
                shift_type = ?,
                master_role = ?,
                status = ?,
                mileage = ?,
                complaint = ?,
                notes = ?,
                payment_method = ?,
                payment_status = ?,
                updated_at = datetime('now', 'localtime')
            WHERE id = ?
            """,
            (
                str(data.get("scheduled_date", row["scheduled_date"])).strip(),
                str(data.get("scheduled_time", row["scheduled_time"])).strip(),
                shift_type,
                master_role,
                status,
                mileage,
                str(data.get("complaint", row["complaint"])).strip(),
                str(data.get("notes", row["notes"])).strip(),
                payment_method,
                payment_status,
                order_id,
            ),
        )
        if "next_visit_notes" in data:
            conn.execute(
                "UPDATE vehicles SET next_visit_notes = ? WHERE id = ?",
                (str(data["next_visit_notes"]).strip(), row["vehicle_id"]),
            )
        conn.commit()
    finally:
        conn.close()
    return get_order(order_id, db_path)


def delete_order(order_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> bool:
    conn = get_connection(db_path)
    try:
        cur = conn.execute("DELETE FROM orders WHERE id = ?", (order_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def add_work(order_id: int, data: dict[str, Any], db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any]:
    conn = get_connection(db_path)
    try:
        title = str(data.get("title", "")).strip()
        if not title:
            raise ValueError("Название работы обязательно")
        price = float(data.get("price", 0) or 0)
        master_role = str(data.get("master_role", "worker")).strip()
        if master_role not in VALID_ROLES:
            master_role = "worker"
        done = 1 if data.get("done") else 0

        cur = conn.execute(
            "INSERT INTO order_works (order_id, title, price, master_role, done) VALUES (?, ?, ?, ?, ?)",
            (order_id, title, price, master_role, done),
        )
        conn.execute("UPDATE orders SET updated_at = datetime('now', 'localtime') WHERE id = ?", (order_id,))
        conn.commit()
        row = conn.execute("SELECT * FROM order_works WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)
    finally:
        conn.close()


def update_work(work_id: int, data: dict[str, Any], db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM order_works WHERE id = ?", (work_id,)).fetchone()
        if not row:
            return None
        title = str(data.get("title", row["title"])).strip()
        if not title:
            raise ValueError("Название работы обязательно")
        price = float(data.get("price", row["price"]) or 0)
        master_role = str(data.get("master_role", row["master_role"])).strip()
        if master_role not in VALID_ROLES:
            master_role = row["master_role"]
        done = int(bool(data["done"])) if "done" in data else row["done"]

        conn.execute(
            "UPDATE order_works SET title = ?, price = ?, master_role = ?, done = ? WHERE id = ?",
            (title, price, master_role, done, work_id),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM order_works WHERE id = ?", (work_id,)).fetchone()
        return dict(updated)
    finally:
        conn.close()


def delete_work(work_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> bool:
    conn = get_connection(db_path)
    try:
        cur = conn.execute("DELETE FROM order_works WHERE id = ?", (work_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def add_part(order_id: int, data: dict[str, Any], db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any]:
    conn = get_connection(db_path)
    try:
        name = str(data.get("name", "")).strip()
        if not name:
            raise ValueError("Название запчасти обязательно")
        qty = max(1, int(data.get("qty", 1) or 1))
        cost_price = float(data.get("cost_price", 0) or 0)
        sell_price = float(data.get("sell_price", 0) or 0)
        status = str(data.get("status", "to_order")).strip()
        if status not in VALID_PART_STATUSES:
            status = "to_order"

        cur = conn.execute(
            """
            INSERT INTO order_parts (order_id, name, article, qty, cost_price, sell_price, status, supplier_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_id,
                name,
                str(data.get("article", "")).strip(),
                qty,
                cost_price,
                sell_price,
                status,
                str(data.get("supplier_url", "")).strip(),
            ),
        )
        conn.execute("UPDATE orders SET updated_at = datetime('now', 'localtime') WHERE id = ?", (order_id,))
        conn.commit()
        row = conn.execute("SELECT * FROM order_parts WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)
    finally:
        conn.close()


def update_part(part_id: int, data: dict[str, Any], db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM order_parts WHERE id = ?", (part_id,)).fetchone()
        if not row:
            return None
        name = str(data.get("name", row["name"])).strip()
        if not name:
            raise ValueError("Название запчасти обязательно")
        status = str(data.get("status", row["status"])).strip()
        if status not in VALID_PART_STATUSES:
            raise ValueError("Некорректный статус запчасти")

        conn.execute(
            """
            UPDATE order_parts
            SET name = ?, article = ?, qty = ?, cost_price = ?, sell_price = ?, status = ?, supplier_url = ?
            WHERE id = ?
            """,
            (
                name,
                str(data.get("article", row["article"])).strip(),
                max(1, int(data.get("qty", row["qty"]) or 1)),
                float(data.get("cost_price", row["cost_price"]) or 0),
                float(data.get("sell_price", row["sell_price"]) or 0),
                status,
                str(data.get("supplier_url", row["supplier_url"])).strip(),
                part_id,
            ),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM order_parts WHERE id = ?", (part_id,)).fetchone()
        return dict(updated)
    finally:
        conn.close()


def delete_part(part_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> bool:
    conn = get_connection(db_path)
    try:
        cur = conn.execute("DELETE FROM order_parts WHERE id = ?", (part_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def list_parts(status: str | None = None, only_active_orders: bool = True, db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        clauses: list[str] = []
        params: list[Any] = []
        if only_active_orders:
            clauses.append("o.status != 'completed'")
        if status and status != "all":
            clauses.append("p.status = ?")
            params.append(status)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = conn.execute(
            f"""
            SELECT p.*, o.scheduled_date, o.status AS order_status,
                   v.id AS vehicle_id, v.plate, v.make_model, v.vin,
                   c.last_name, c.first_name
            FROM order_parts p
            JOIN orders o ON o.id = p.order_id
            JOIN vehicles v ON v.id = o.vehicle_id
            JOIN clients c ON c.id = v.client_id
            {where_sql}
            ORDER BY
                CASE p.status
                    WHEN 'to_order' THEN 1
                    WHEN 'ordered' THEN 2
                    WHEN 'arrived' THEN 3
                    ELSE 4
                END,
                o.scheduled_date ASC,
                p.id DESC
            """,
            params,
        ).fetchall()
        return rows_to_dicts(rows)
    finally:
        conn.close()


def get_report(date_from: str, date_to: str, db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any]:
    conn = get_connection(db_path)
    try:
        settings_rows = conn.execute("SELECT key, value FROM settings").fetchall()
        settings = {r["key"]: r["value"] for r in settings_rows}
        worker_percent = float(settings.get("worker_percent", "40") or 40)

        orders = conn.execute(
            """
            SELECT id, status, master_role, scheduled_date, payment_status
            FROM orders
            WHERE scheduled_date >= ? AND scheduled_date <= ?
            """,
            (date_from, date_to),
        ).fetchall()

        order_ids = [o["id"] for o in orders]
        unpaid_order_ids = {o["id"] for o in orders if o["status"] == "completed" and o["payment_status"] == "unpaid"}
        worker_works_sum = 0.0
        owner_works_sum = 0.0
        worker_works_count = 0
        owner_works_count = 0
        parts_cost = 0.0
        parts_sell = 0.0
        unpaid_total = 0.0

        if order_ids:
            placeholders = ",".join("?" for _ in order_ids)
            works = conn.execute(
                f"SELECT order_id, price, master_role FROM order_works WHERE order_id IN ({placeholders})",
                order_ids,
            ).fetchall()
            for w in works:
                price = float(w["price"])
                if w["order_id"] in unpaid_order_ids:
                    unpaid_total += price
                if w["master_role"] == "worker":
                    worker_works_sum += price
                    worker_works_count += 1
                else:
                    owner_works_sum += price
                    owner_works_count += 1

            parts = conn.execute(
                f"SELECT order_id, qty, cost_price, sell_price FROM order_parts WHERE order_id IN ({placeholders})",
                order_ids,
            ).fetchall()
            for p in parts:
                qty = int(p["qty"])
                parts_cost += float(p["cost_price"]) * qty
                sell = float(p["sell_price"]) * qty
                parts_sell += sell
                if p["order_id"] in unpaid_order_ids:
                    unpaid_total += sell

        worker_payout = round(worker_works_sum * (worker_percent / 100.0), 2)
        works_total = round(worker_works_sum + owner_works_sum, 2)
        parts_profit = round(parts_sell - parts_cost, 2)
        total_revenue = round(works_total + parts_sell, 2)
        owner_net = round(works_total - worker_payout + parts_profit, 2)

        return {
            "date_from": date_from,
            "date_to": date_to,
            "orders_total": len(orders),
            "orders_completed": sum(1 for o in orders if o["status"] == "completed"),
            "worker_percent": worker_percent,
            "worker_works_sum": round(worker_works_sum, 2),
            "worker_works_count": worker_works_count,
            "worker_payout": worker_payout,
            "owner_works_sum": round(owner_works_sum, 2),
            "owner_works_count": owner_works_count,
            "works_total": works_total,
            "parts_cost": round(parts_cost, 2),
            "parts_sell": round(parts_sell, 2),
            "parts_profit": parts_profit,
            "total_revenue": total_revenue,
            "owner_net": owner_net,
            "unpaid_total": round(unpaid_total, 2),
        }
    finally:
        conn.close()


def add_photo_record(order_id: int, filename: str, caption: str = "", db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any]:
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "INSERT INTO order_photos (order_id, filename, caption) VALUES (?, ?, ?)",
            (order_id, filename, caption.strip()),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM order_photos WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)
    finally:
        conn.close()


def delete_photo_record(photo_id: int, db_path: Path | str = DEFAULT_DB_PATH) -> str | None:
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT filename FROM order_photos WHERE id = ?", (photo_id,)).fetchone()
        if not row:
            return None
        conn.execute("DELETE FROM order_photos WHERE id = ?", (photo_id,))
        conn.commit()
        return str(row["filename"])
    finally:
        conn.close()


def reset_all_data(db_path: Path | str = DEFAULT_DB_PATH) -> None:
    conn = get_connection(db_path)
    try:
        conn.executescript(
            """
            DELETE FROM order_photos;
            DELETE FROM order_parts;
            DELETE FROM order_works;
            DELETE FROM orders;
            DELETE FROM vehicles;
            DELETE FROM clients;
            """
        )
        conn.commit()
    finally:
        conn.close()


def get_statistics(days: int = 14, db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any]:
    from datetime import date, timedelta

    conn = get_connection(db_path)
    try:
        settings_rows = conn.execute("SELECT key, value FROM settings").fetchall()
        settings = {r["key"]: r["value"] for r in settings_rows}
        worker_percent = float(settings.get("worker_percent", "40") or 40)

        today = date.today()
        if days > 0:
            date_from = (today - timedelta(days=days - 1)).isoformat()
            orders = conn.execute(
                "SELECT id, scheduled_date, status, payment_status FROM orders WHERE scheduled_date >= ?",
                (date_from,),
            ).fetchall()
        else:
            orders = conn.execute(
                "SELECT id, scheduled_date, status, payment_status FROM orders"
            ).fetchall()

        order_ids = [o["id"] for o in orders]
        by_day: dict[str, dict[str, Any]] = {}
        chart_days = min(days, 14) if days > 0 else 14
        for i in range(chart_days - 1, -1, -1):
            d_iso = (today - timedelta(days=i)).isoformat()
            by_day[d_iso] = {"date": d_iso, "orders": 0, "revenue": 0.0}

        order_to_day = {o["id"]: o["scheduled_date"] for o in orders}
        for o in orders:
            d_iso = o["scheduled_date"]
            if d_iso in by_day:
                by_day[d_iso]["orders"] += 1

        worker_works = 0.0
        owner_works = 0.0
        parts_cost = 0.0
        parts_sell = 0.0
        unpaid_total = 0.0
        unpaid_ids = {o["id"] for o in orders if o["status"] == "completed" and o["payment_status"] == "unpaid"}
        work_stats: dict[str, dict[str, Any]] = {}

        if order_ids:
            placeholders = ",".join("?" for _ in order_ids)
            works = conn.execute(
                f"SELECT order_id, title, price, master_role FROM order_works WHERE order_id IN ({placeholders})",
                order_ids,
            ).fetchall()
            for w in works:
                price = float(w["price"])
                d_iso = order_to_day.get(w["order_id"])
                if d_iso in by_day:
                    by_day[d_iso]["revenue"] += price
                if w["order_id"] in unpaid_ids:
                    unpaid_total += price
                if w["master_role"] == "worker":
                    worker_works += price
                else:
                    owner_works += price
                t = str(w["title"]).strip()
                if t not in work_stats:
                    work_stats[t] = {"title": t, "count": 0, "sum": 0.0}
                work_stats[t]["count"] += 1
                work_stats[t]["sum"] += price

            parts = conn.execute(
                f"SELECT order_id, qty, cost_price, sell_price FROM order_parts WHERE order_id IN ({placeholders})",
                order_ids,
            ).fetchall()
            for p in parts:
                qty = int(p["qty"])
                sell = float(p["sell_price"]) * qty
                parts_cost += float(p["cost_price"]) * qty
                parts_sell += sell
                d_iso = order_to_day.get(p["order_id"])
                if d_iso in by_day:
                    by_day[d_iso]["revenue"] += sell
                if p["order_id"] in unpaid_ids:
                    unpaid_total += sell

        works_total = worker_works + owner_works
        total_revenue = round(works_total + parts_sell, 2)
        worker_payout = round(worker_works * (worker_percent / 100.0), 2)
        owner_net = round(works_total - worker_payout + (parts_sell - parts_cost), 2)
        avg_check = round(total_revenue / len(orders), 2) if orders else 0.0
        top_works = sorted(work_stats.values(), key=lambda x: (-x["count"], -x["sum"]))[:5]

        return {
            "orders_total": len(orders),
            "orders_completed": sum(1 for o in orders if o["status"] == "completed"),
            "total_revenue": total_revenue,
            "avg_check": avg_check,
            "owner_net": owner_net,
            "unpaid_total": round(unpaid_total, 2),
            "worker_works": round(worker_works, 2),
            "owner_works": round(owner_works, 2),
            "parts_sell": round(parts_sell, 2),
            "daily": [
                {"date": k, "orders": v["orders"], "revenue": round(v["revenue"], 2)}
                for k, v in by_day.items()
            ],
            "top_works": [
                {"title": w["title"], "count": w["count"], "sum": round(w["sum"], 2)}
                for w in top_works
            ],
        }
    finally:
        conn.close()
