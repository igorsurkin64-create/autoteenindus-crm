"""Financial reports and statistics (owner only). One aggregation, two views."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from typing import Any, Sequence

import validation as val

_ROLLUP_SQL = """
    SELECT o.id, o.scheduled_date, o.status, o.payment_status,
           COALESCE(w.worker_sum, 0) AS worker_sum, COALESCE(w.worker_cnt, 0) AS worker_cnt,
           COALESCE(w.owner_sum, 0)  AS owner_sum,  COALESCE(w.owner_cnt, 0)  AS owner_cnt,
           COALESCE(p.sell, 0) AS parts_sell, COALESCE(p.cost, 0) AS parts_cost
    FROM orders o
    LEFT JOIN (
        SELECT order_id,
               SUM(CASE WHEN master_role = 'worker' THEN price ELSE 0 END) AS worker_sum,
               SUM(CASE WHEN master_role = 'worker' THEN 1 ELSE 0 END)     AS worker_cnt,
               SUM(CASE WHEN master_role != 'worker' THEN price ELSE 0 END) AS owner_sum,
               SUM(CASE WHEN master_role != 'worker' THEN 1 ELSE 0 END)     AS owner_cnt
        FROM order_works GROUP BY order_id
    ) w ON w.order_id = o.id
    LEFT JOIN (
        SELECT order_id, SUM(sell_price * qty) AS sell, SUM(cost_price * qty) AS cost
        FROM order_parts GROUP BY order_id
    ) p ON p.order_id = o.id
"""


def _worker_percent(conn: sqlite3.Connection) -> float:
    row = conn.execute("SELECT value FROM settings WHERE key = 'worker_percent'").fetchone()
    try:
        return float(row["value"]) if row else 40.0
    except ValueError:
        return 40.0


def _rollup(rows: Sequence[sqlite3.Row], percent: float) -> dict[str, Any]:
    worker_sum = sum(r["worker_sum"] for r in rows)
    owner_sum = sum(r["owner_sum"] for r in rows)
    parts_sell = sum(r["parts_sell"] for r in rows)
    parts_cost = sum(r["parts_cost"] for r in rows)
    unpaid = sum(
        r["worker_sum"] + r["owner_sum"] + r["parts_sell"]
        for r in rows
        if r["status"] == "completed" and r["payment_status"] == "unpaid"
    )
    works_total = worker_sum + owner_sum
    payout = worker_sum * percent / 100.0
    return {
        "orders_total": len(rows),
        "orders_completed": sum(1 for r in rows if r["status"] == "completed"),
        "worker_percent": percent,
        "worker_works_sum": round(worker_sum, 2),
        "worker_works_count": sum(r["worker_cnt"] for r in rows),
        "worker_payout": round(payout, 2),
        "owner_works_sum": round(owner_sum, 2),
        "owner_works_count": sum(r["owner_cnt"] for r in rows),
        "works_total": round(works_total, 2),
        "parts_cost": round(parts_cost, 2),
        "parts_sell": round(parts_sell, 2),
        "parts_profit": round(parts_sell - parts_cost, 2),
        "total_revenue": round(works_total + parts_sell, 2),
        "owner_net": round(works_total - payout + (parts_sell - parts_cost), 2),
        "unpaid_total": round(unpaid, 2),
    }


def get_report(conn: sqlite3.Connection, date_from: str, date_to: str) -> dict[str, Any]:
    start = val.iso_date(date_from, "Alates")
    end = val.iso_date(date_to, "Kuni")
    if start > end:
        raise val.ValidationError("Alguskuupäev on hilisem kui lõppkuupäev")
    rows = conn.execute(
        _ROLLUP_SQL + " WHERE o.scheduled_date >= ? AND o.scheduled_date <= ?", (start, end)
    ).fetchall()
    return {"date_from": start, "date_to": end, **_rollup(rows, _worker_percent(conn))}


def get_statistics(conn: sqlite3.Connection, days: int = 14) -> dict[str, Any]:
    days = val.integer(days, "Päevad", min_value=0, max_value=3650, required=True)  # 0 = all time
    today = date.today()
    where, params = "", []
    if days > 0:
        where, params = " WHERE o.scheduled_date >= ?", [(today - timedelta(days=days - 1)).isoformat()]
    rows = conn.execute(_ROLLUP_SQL + where, params).fetchall()
    totals = _rollup(rows, _worker_percent(conn))

    chart_days = min(days, 14) if days > 0 else 14
    daily = {
        (today - timedelta(days=offset)).isoformat(): {"orders": 0, "revenue": 0.0}
        for offset in range(chart_days - 1, -1, -1)
    }
    for r in rows:
        bucket = daily.get(r["scheduled_date"])
        if bucket:
            bucket["orders"] += 1
            bucket["revenue"] += r["worker_sum"] + r["owner_sum"] + r["parts_sell"]

    top = conn.execute(
        f"""SELECT TRIM(w.title) AS title, COUNT(*) AS count, SUM(w.price) AS sum
            FROM order_works w JOIN orders o ON o.id = w.order_id
            {where}
            GROUP BY TRIM(w.title) ORDER BY count DESC, sum DESC LIMIT 5""",
        params,
    ).fetchall()

    return {
        "orders_total": totals["orders_total"],
        "orders_completed": totals["orders_completed"],
        "total_revenue": totals["total_revenue"],
        "avg_check": round(totals["total_revenue"] / totals["orders_total"], 2) if totals["orders_total"] else 0.0,
        "owner_net": totals["owner_net"],
        "unpaid_total": totals["unpaid_total"],
        "worker_works": totals["worker_works_sum"],
        "owner_works": totals["owner_works_sum"],
        "parts_sell": totals["parts_sell"],
        "daily": [{"date": d, "orders": b["orders"], "revenue": round(b["revenue"], 2)} for d, b in daily.items()],
        "top_works": [{"title": r["title"], "count": r["count"], "sum": round(r["sum"], 2)} for r in top],
    }
