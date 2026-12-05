import base64
import json
import mimetypes
import socket
import subprocess
import sys
import threading
import uuid
import webbrowser
from datetime import date
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from db import DEFAULT_DB_PATH, init_db
from services import (
    add_part,
    add_photo_record,
    add_work,
    create_order,
    delete_order,
    delete_part,
    delete_photo_record,
    delete_vehicle,
    delete_work,
    get_order,
    get_report,
    get_settings,
    get_statistics,
    get_vehicle_detail,
    list_orders,
    list_parts,
    reset_all_data,
    search_clients,
    search_vehicles,
    update_order,
    update_part,
    update_settings,
    update_vehicle,
    update_work,
)

BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
DATA_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
STATIC_DIR = BUNDLE_DIR / "static"
UPLOADS_DIR = DATA_DIR / "uploads"


def get_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


class AppHandler(BaseHTTPRequestHandler):
    db_path: Path = DEFAULT_DB_PATH

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, data: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, message: str, status: int = HTTPStatus.BAD_REQUEST) -> None:
        self._send_json({"error": message}, status=status)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        if not raw:
            return {}
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Ожидался JSON-объект")
        return data

    def _serve_file_from(self, base_dir: Path, rel_path: str) -> None:
        clean = rel_path.lstrip("/") or "index.html"
        target = (base_dir / clean).resolve()
        if not str(target).startswith(str(base_dir.resolve())) or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return
        mime, _ = mimetypes.guess_type(str(target))
        content = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path.startswith("/uploads/"):
            UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
            self._serve_file_from(UPLOADS_DIR, path[len("/uploads/"):])
            return

        if not path.startswith("/api/"):
            self._serve_file_from(STATIC_DIR, path)
            return

        try:
            if path == "/api/bootstrap":
                today = date.today().isoformat()
                self._send_json(
                    {
                        "today": today,
                        "settings": get_settings(self.db_path),
                        "active_orders": list_orders(status="active", db_path=self.db_path),
                    }
                )
                return

            if path == "/api/settings":
                self._send_json(get_settings(self.db_path))
                return

            if path == "/api/clients":
                q = qs.get("q", [""])[0]
                self._send_json(search_clients(q, self.db_path))
                return

            if path == "/api/vehicles":
                q = qs.get("q", [""])[0]
                self._send_json(search_vehicles(q, self.db_path))
                return

            if path.startswith("/api/vehicles/"):
                vid = int(path.split("/")[3])
                detail = get_vehicle_detail(vid, self.db_path)
                if not detail:
                    self._send_error_json("Автомобиль не найден", HTTPStatus.NOT_FOUND)
                    return
                self._send_json(detail)
                return

            if path == "/api/orders":
                self._send_json(
                    list_orders(
                        date=qs.get("date", [None])[0],
                        date_from=qs.get("from", [None])[0],
                        date_to=qs.get("to", [None])[0],
                        status=qs.get("status", [None])[0],
                        db_path=self.db_path,
                    )
                )
                return

            if path.startswith("/api/orders/"):
                oid = int(path.split("/")[3])
                order = get_order(oid, self.db_path)
                if not order:
                    self._send_error_json("Заказ не найден", HTTPStatus.NOT_FOUND)
                    return
                self._send_json(order)
                return

            if path == "/api/parts":
                status = qs.get("status", [None])[0]
                only_active = qs.get("active", ["1"])[0] != "0"
                self._send_json(list_parts(status=status, only_active_orders=only_active, db_path=self.db_path))
                return

            if path == "/api/reports":
                today = date.today().isoformat()
                date_from = qs.get("from", [today])[0]
                date_to = qs.get("to", [today])[0]
                self._send_json(get_report(date_from, date_to, self.db_path))
                return

            if path == "/api/stats":
                days = int(qs.get("days", ["14"])[0] or 14)
                self._send_json(get_statistics(days, self.db_path))
                return

            self._send_error_json("Неизвестный маршрут API", HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            self._send_error_json(str(exc), HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            self._send_error_json(f"Ошибка сервера: {exc}", HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            data = self._read_json()

            if path == "/api/orders":
                created = create_order(data, self.db_path)
                self._send_json(created, HTTPStatus.CREATED)
                return

            parts = [p for p in path.split("/") if p]
            if len(parts) == 4 and parts[0] == "api" and parts[1] == "orders" and parts[3] == "works":
                oid = int(parts[2])
                created = add_work(oid, data, self.db_path)
                self._send_json(created, HTTPStatus.CREATED)
                return

            if len(parts) == 4 and parts[0] == "api" and parts[1] == "orders" and parts[3] == "parts":
                oid = int(parts[2])
                created = add_part(oid, data, self.db_path)
                self._send_json(created, HTTPStatus.CREATED)
                return

            if len(parts) == 4 and parts[0] == "api" and parts[1] == "orders" and parts[3] == "photos":
                oid = int(parts[2])
                data_url = str(data.get("data_url", ""))
                caption = str(data.get("caption", ""))
                if "," not in data_url:
                    raise ValueError("Vigane pildifail")
                header, b64 = data_url.split(",", 1)
                ext = ".png" if "png" in header else ".jpg"
                UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
                fname = f"order_{oid}_{uuid.uuid4().hex[:10]}{ext}"
                (UPLOADS_DIR / fname).write_bytes(base64.b64decode(b64))
                created = add_photo_record(oid, fname, caption, self.db_path)
                self._send_json(created, HTTPStatus.CREATED)
                return

            if path == "/api/reset":
                reset_all_data(self.db_path)
                if UPLOADS_DIR.exists():
                    for f in UPLOADS_DIR.iterdir():
                        if f.is_file():
                            f.unlink(missing_ok=True)
                self._send_json({"ok": True})
                return

            if path == "/api/git-update":
                proc = subprocess.run(
                    ["git", "pull", "--ff-only"],
                    cwd=str(Path(__file__).parent),
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                out = (proc.stdout or proc.stderr or "").strip()
                if proc.returncode != 0:
                    raise ValueError(f"Uuendamine ebaõnnestus: {out}")
                if "Already up to date" in out:
                    msg = "Kõik on juba uusim versioon!"
                else:
                    msg = "Programm uuendatud! Taaskäivita server (start.bat) või värskenda leht."
                self._send_json({"ok": True, "message": msg, "output": out})
                return

            self._send_error_json("Tundmatu API aadress", HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            self._send_error_json(str(exc), HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            self._send_error_json(f"Ошибка сервера: {exc}", HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_PUT(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            data = self._read_json()

            if path == "/api/settings":
                self._send_json(update_settings(data, self.db_path))
                return

            parts = [p for p in path.split("/") if p]
            if len(parts) == 3 and parts[0] == "api" and parts[1] == "vehicles":
                vid = int(parts[2])
                updated = update_vehicle(vid, data, self.db_path)
                if not updated:
                    self._send_error_json("Автомобиль не найден", HTTPStatus.NOT_FOUND)
                    return
                self._send_json(updated)
                return

            if len(parts) == 3 and parts[0] == "api" and parts[1] == "orders":
                oid = int(parts[2])
                updated = update_order(oid, data, self.db_path)
                if not updated:
                    self._send_error_json("Заказ не найден", HTTPStatus.NOT_FOUND)
                    return
                self._send_json(updated)
                return

            if len(parts) == 3 and parts[0] == "api" and parts[1] == "works":
                wid = int(parts[2])
                updated = update_work(wid, data, self.db_path)
                if not updated:
                    self._send_error_json("Работа не найдена", HTTPStatus.NOT_FOUND)
                    return
                self._send_json(updated)
                return

            if len(parts) == 3 and parts[0] == "api" and parts[1] == "parts":
                pid = int(parts[2])
                updated = update_part(pid, data, self.db_path)
                if not updated:
                    self._send_error_json("Запчасть не найдена", HTTPStatus.NOT_FOUND)
                    return
                self._send_json(updated)
                return

            self._send_error_json("Неизвестный маршрут API", HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            self._send_error_json(str(exc), HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            self._send_error_json(f"Ошибка сервера: {exc}", HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            parts = [p for p in path.split("/") if p]
            if len(parts) == 3 and parts[0] == "api":
                item_id = int(parts[2])
                if parts[1] == "orders":
                    ok = delete_order(item_id, self.db_path)
                elif parts[1] == "vehicles":
                    ok = delete_vehicle(item_id, self.db_path)
                elif parts[1] == "works":
                    ok = delete_work(item_id, self.db_path)
                elif parts[1] == "parts":
                    ok = delete_part(item_id, self.db_path)
                elif parts[1] == "photos":
                    fname = delete_photo_record(item_id, self.db_path)
                    ok = fname is not None
                    if fname and (UPLOADS_DIR / fname).is_file():
                        (UPLOADS_DIR / fname).unlink(missing_ok=True)
                else:
                    self._send_error_json("Tundmatu API aadress", HTTPStatus.NOT_FOUND)
                    return
                if not ok:
                    self._send_error_json("Запись не найдена", HTTPStatus.NOT_FOUND)
                    return
                self._send_json({"ok": True})
                return

            self._send_error_json("Неизвестный маршрут API", HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            self._send_error_json(str(exc), HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            self._send_error_json(f"Ошибка сервера: {exc}", HTTPStatus.INTERNAL_SERVER_ERROR)


def create_server(host: str = "0.0.0.0", port: int = 8765, db_path: Path = DEFAULT_DB_PATH) -> ThreadingHTTPServer:
    init_db(db_path)

    class ConfiguredHandler(AppHandler):
        pass

    ConfiguredHandler.db_path = db_path
    return ThreadingHTTPServer((host, port), ConfiguredHandler)


def main() -> None:
    port = 8765
    server = create_server("0.0.0.0", port, DEFAULT_DB_PATH)
    local_ip = get_local_ip()
    print("=" * 56)
    print("  Autoteenindus on käivitatud!")
    print(f"  Selles arvutis:     http://localhost:{port}")
    print(f"  Telefonist (Wi-Fi): http://{local_ip}:{port}")
    print("  Sulgemiseks vajuta Ctrl+C või sulge see aken")
    print("=" * 56)
    if getattr(sys, "frozen", False):
        threading.Timer(0.8, lambda: webbrowser.open(f"http://localhost:{port}")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer peatatud.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
