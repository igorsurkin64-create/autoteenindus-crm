"""Functional tests: the workflows the garage actually uses."""
from __future__ import annotations

import base64

from tests.base import FAKE_JPEG, FAKE_PNG, ServerTestCase


def data_url(raw: bytes, mime: str = "image/png") -> str:
    return f"data:{mime};base64,{base64.b64encode(raw).decode()}"


class OrderWorkflowTests(ServerTestCase):
    def test_full_workflow_and_owner_report(self) -> None:
        order = self.make_order(
            "а 123 бв 77", make_model="Kia Rio", status="on_lift", master_role="worker",
            works=[{"title": "Замена шаровой", "price": 2000, "master_role": "worker", "done": True},
                   {"title": "Сварка защиты", "price": 1500, "master_role": "owner", "done": True}],
        )
        self.assertEqual(order["plate"], "А 123 БВ 77")
        self.assertEqual(order["works_total"], 3500)

        _, part, _ = self.call("POST", f"/api/orders/{order['id']}/parts",
                               {"name": "Шаровая", "qty": 2, "cost_price": 800, "sell_price": 1200})
        self.call("PUT", f"/api/parts/{part['id']}", {"status": "arrived"})

        status, found, _ = self.call("GET", "/api/vehicles?q=%D0%B0123%D0%B1%D0%B277")
        self.assertEqual((status, len(found)), (200, 1))

        again = self.make_order("А123БВ77", complaint="ТО", scheduled_time="18:30", master_role="owner")
        self.assertEqual(again["vehicle_id"], order["vehicle_id"])

        self.login()
        _, report, _ = self.call("GET", "/api/reports?from=2026-12-05&to=2026-12-05")
        self.assertEqual(report["orders_total"], 2)
        self.assertEqual(report["worker_payout"], 800.0)  # 40% of 2000
        self.assertEqual(report["parts_profit"], 800.0)
        self.assertEqual(report["total_revenue"], 5900.0)
        self.assertEqual(report["owner_net"], 3500.0)

    def test_statistics_shape(self) -> None:
        self.make_order(works=[{"title": "Õlivahetus", "price": 45}])
        self.login()
        status, stats, _ = self.call("GET", "/api/stats?days=7")
        self.assertEqual(status, 200)
        self.assertEqual(len(stats["daily"]), 7)
        self.assertEqual(stats["top_works"][0]["title"], "Õlivahetus")
        self.assertEqual(self.call("GET", "/api/stats?days=-5")[0], 400)

    def test_create_order_is_atomic(self) -> None:
        status, body, _ = self.call("POST", "/api/orders", {
            "plate": "999 ZZZ", "scheduled_date": "2026-12-05",
            "works": [{"title": "ok", "price": 10}, {"title": "", "price": 5}],
        })
        self.assertEqual(status, 400, body)
        self.assertEqual(self.call("GET", "/api/orders")[1], [])
        self.assertEqual(self.call("GET", "/api/vehicles")[1], [])  # no half-created vehicle either

    def test_checkout_adjusts_total_and_supports_debt(self) -> None:
        order = self.make_order(works=[{"title": "Remont", "price": 100}])
        status, done, _ = self.call("POST", f"/api/orders/{order['id']}/checkout", {
            "works_amount": 130, "payment_method": "debt", "adjustment_title": "Lisatööd"})
        self.assertEqual(status, 200, done)
        self.assertEqual((done["status"], done["payment_status"], done["works_total"]), ("completed", "unpaid", 130))
        self.assertEqual(len(self.call("GET", "/api/orders?status=unpaid")[1]), 1)

        status, paid, _ = self.call("POST", f"/api/orders/{order['id']}/checkout", {
            "works_amount": 130, "payment_method": "cash"})
        self.assertEqual((status, paid["payment_status"]), (200, "paid"))
        self.assertEqual(self.call("GET", "/api/orders?status=unpaid")[1], [])
        self.assertEqual(self.call("POST", f"/api/orders/{order['id']}/checkout",
                                   {"works_amount": 1, "payment_method": "cash"})[0], 400)  # already paid

    def test_multiple_vehicles_per_client_by_phone(self) -> None:
        first = self.make_order("111 AAA", phone="+372 5111 2222")
        second = self.make_order("222 BBB", phone="+37251112222")
        self.assertEqual(first["client_id"], second["client_id"])
        _, detail, _ = self.call("GET", f"/api/vehicles/{first['vehicle_id']}")
        self.assertEqual([v["plate"] for v in detail["other_vehicles"]], ["222 BBB"])

    def test_partial_vehicle_update_keeps_client_data(self) -> None:
        order = self.make_order("333 CCC", first_name="Andres")
        status, _, _ = self.call("PUT", f"/api/vehicles/{order['vehicle_id']}", {"make_model": "Audi A6"})
        self.assertEqual(status, 200)
        _, detail, _ = self.call("GET", f"/api/vehicles/{order['vehicle_id']}")
        self.assertEqual((detail["make_model"], detail["last_name"], detail["first_name"]), ("Audi A6", "Tamm", "Andres"))

    def test_search_treats_wildcards_literally(self) -> None:
        self.make_order("444 DDD")
        self.assertEqual(self.call("GET", "/api/vehicles?q=%25")[1], [])  # '%' must not match everything

    def test_validation_rejects_bad_input(self) -> None:
        order = self.make_order()
        bad = [
            ("POST", f"/api/orders/{order['id']}/works", {"title": "x", "price": "abc"}),
            ("POST", f"/api/orders/{order['id']}/works", {"title": "x" * 500, "price": 1}),
            ("POST", f"/api/orders/{order['id']}/parts", {"name": "p", "qty": 0}),
            ("PUT", f"/api/orders/{order['id']}", {"status": "hacked"}),
            ("PUT", f"/api/orders/{order['id']}", {"scheduled_date": "2026-13-45"}),
            ("POST", "/api/orders", {"plate": "<script>", "scheduled_date": "2026-12-05"}),
            ("POST", "/api/orders", {"plate": "OK 1", "scheduled_date": "2026-12-05", "phone": "call me"}),
        ]
        for method, path, body in bad:
            with self.subTest(path=path, body=body):
                self.assertEqual(self.call(method, path, body)[0], 400)

    def test_unknown_ids_return_404(self) -> None:
        for method, path in (("GET", "/api/orders/999"), ("DELETE", "/api/works/999"), ("GET", "/api/vehicles/999")):
            self.assertEqual(self.call(method, path)[0], 404, path)

    def test_only_one_car_on_lift_at_a_time(self) -> None:
        first = self.make_order("111 LIFT", status="on_lift")
        # Cannot create a second car directly on the lift
        st, body, _ = self.call("POST", "/api/orders", {"plate": "222 LIFT", "scheduled_date": "2026-12-05", "status": "on_lift"})
        self.assertEqual(st, 400)
        self.assertIn("111 LIFT", body["error"])

        # Cannot move an existing scheduled car onto the lift while it is occupied
        second = self.make_order("222 LIFT", status="scheduled")
        st, body, _ = self.call("PUT", f"/api/orders/{second['id']}", {"status": "on_lift"})
        self.assertEqual(st, 400)
        self.assertIn("111 LIFT", body["error"])

        # Move the first car off the lift to waiting_parts -> now the second car can go up
        self.assertEqual(self.call("PUT", f"/api/orders/{first['id']}", {"status": "waiting_parts"})[0], 200)
        self.assertEqual(self.call("PUT", f"/api/orders/{second['id']}", {"status": "on_lift"})[0], 200)


class PhotoTests(ServerTestCase):
    def test_upload_serve_and_cleanup(self) -> None:
        order = self.make_order()
        status, photo, _ = self.call("POST", f"/api/orders/{order['id']}/photos", {"data_url": data_url(FAKE_PNG)})
        self.assertEqual(status, 201, photo)
        stored = self.uploads / photo["filename"]
        self.assertTrue(stored.is_file())
        self.assertTrue(photo["filename"].endswith(".png"))

        status, body, response = self.call("GET", f"/uploads/{photo['filename']}")
        self.assertEqual((status, response.getheader("Content-Type")), (200, "image/png"))
        self.assertIn("sandbox", response.getheader("Content-Security-Policy"))

        self.call("DELETE", f"/api/photos/{photo['id']}")
        self.assertFalse(stored.exists())

    def test_extension_comes_from_content_not_from_claim(self) -> None:
        order = self.make_order()
        _, photo, _ = self.call("POST", f"/api/orders/{order['id']}/photos",
                                {"data_url": data_url(FAKE_JPEG, "image/png")})  # claims PNG, is JPEG
        self.assertTrue(photo["filename"].endswith(".jpg"))

    def test_deleting_vehicle_removes_its_files(self) -> None:
        order = self.make_order()
        _, photo, _ = self.call("POST", f"/api/orders/{order['id']}/photos", {"data_url": data_url(FAKE_JPEG, "image/jpeg")})
        self.login()
        self.assertEqual(self.call("DELETE", f"/api/vehicles/{order['vehicle_id']}")[0], 200)
        self.assertFalse((self.uploads / photo["filename"]).exists())
        self.assertEqual(self.call("GET", "/api/clients")[1], [])  # orphaned client is removed too
