import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

from server import create_server


class AutoServiceAppTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test.db"
        self.server = create_server("127.0.0.1", 0, self.db_path)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmp_dir.cleanup()

    def _req(self, method: str, path: str, payload: dict | None = None) -> tuple[int, dict | list]:
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = Request(url, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        with urlopen(req) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return resp.status, body

    def test_full_order_workflow_and_report(self) -> None:
        status, boot = self._req("GET", "/api/bootstrap")
        self.assertEqual(status, 200)
        self.assertEqual(boot["settings"]["worker_percent"], "40")

        # 1. Создаём заказ-наряд (работник утром)
        status, order1 = self._req(
            "POST",
            "/api/orders",
            {
                "plate": "а 123 бв 77",
                "last_name": "Иванов",
                "first_name": "Сергей",
                "phone": "+79001112233",
                "make_model": "Kia Rio",
                "scheduled_date": "2026-12-04",
                "scheduled_time": "09:30",
                "master_role": "worker",
                "status": "on_lift",
                "complaint": "Стук спереди",
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(order1["plate"], "А 123 БВ 77")

        # 2. Добавляем работу работника и работу владельца
        self._req(
            "POST",
            f"/api/orders/{order1['id']}/works",
            {"title": "Замена шаровой", "price": 2000, "master_role": "worker", "done": True},
        )
        self._req(
            "POST",
            f"/api/orders/{order1['id']}/works",
            {"title": "Сварка защиты", "price": 1500, "master_role": "owner", "done": True},
        )

        # 3. Добавляем запчасть и переводим статус
        _, part = self._req(
            "POST",
            f"/api/orders/{order1['id']}/parts",
            {
                "name": "Шаровая опора",
                "article": "CTR-123",
                "qty": 2,
                "cost_price": 800,
                "sell_price": 1200,
                "status": "to_order",
            },
        )
        self._req("PUT", f"/api/parts/{part['id']}", {"status": "arrived"})

        # 4. Поиск по госномеру без пробелов и в нижнем регистре
        _, vehicles = self._req("GET", f"/api/vehicles?q={quote('а123бв77')}")
        self.assertEqual(len(vehicles), 1)
        self.assertEqual(vehicles[0]["last_name"], "Иванов")

        # 5. Повторный визит той же машины подтягивает существующего клиента
        _, order2 = self._req(
            "POST",
            "/api/orders",
            {
                "plate": "А123БВ77",
                "scheduled_date": "2026-12-04",
                "scheduled_time": "18:30",
                "master_role": "owner",
                "complaint": "ТО масло",
            },
        )
        self.assertEqual(order2["vehicle_id"], order1["vehicle_id"])

        # 6. Проверяем отчёт по выработке
        _, report = self._req("GET", "/api/reports?from=2026-12-04&to=2026-12-04")
        self.assertEqual(report["orders_total"], 2)
        self.assertEqual(report["worker_works_sum"], 2000.0)
        self.assertEqual(report["worker_payout"], 800.0)  # 40% от 2000
        self.assertEqual(report["owner_works_sum"], 1500.0)
        self.assertEqual(report["parts_cost"], 1600.0)
        self.assertEqual(report["parts_sell"], 2400.0)
        self.assertEqual(report["parts_profit"], 800.0)
        self.assertEqual(report["total_revenue"], 5900.0)
        self.assertEqual(report["owner_net"], 3500.0)  # 3500 - 800 + 800

    def test_static_index_served(self) -> None:
        with urlopen(f"http://127.0.0.1:{self.port}/") as resp:
            html = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            self.assertIn("Autoteenindus", html)

    def test_multiple_vehicles_per_client(self) -> None:
        _, o1 = self._req(
            "POST",
            "/api/orders",
            {
                "plate": "111 AAA",
                "last_name": "Tamm",
                "first_name": "Andres",
                "phone": "+372 5111 2222",
                "make_model": "VW Golf",
                "scheduled_date": "2026-12-05",
            },
        )
        _, o2 = self._req(
            "POST",
            "/api/orders",
            {
                "plate": "222 BBB",
                "last_name": "Tamm",
                "first_name": "Andres",
                "phone": "+37251112222",
                "make_model": "Audi A6",
                "scheduled_date": "2026-12-05",
            },
        )
        self.assertEqual(o1["client_id"], o2["client_id"])
        _, v1 = self._req("GET", f"/api/vehicles/{o1['vehicle_id']}")
        self.assertEqual(len(v1["other_vehicles"]), 1)
        self.assertEqual(v1["other_vehicles"][0]["plate"], "222 BBB")


if __name__ == "__main__":
    unittest.main()
