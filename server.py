"""HTTP layer: routing, request guards and static files (standard library only)."""
from __future__ import annotations

import base64
import binascii
import ipaddress
import json
import logging
import os
import re
import socket
import sqlite3
import sys
import threading
import uuid
import webbrowser
from dataclasses import dataclass, field
from datetime import date
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from math import ceil
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlsplit

import config
import services
from auth import SessionManager, verify_pin
from db import connect, init_db
from services.common import NotFound
from validation import ValidationError, parse_json_body

log = logging.getLogger("autoteenindus")

UPLOAD_NAME = re.compile(r"^order_\d+_[0-9a-f]{10}\.(jpg|png)$")
HOST_LABEL = re.compile(r"^[a-z0-9-]+$")
STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".json": "application/json",
}
UPLOAD_TYPES = {".jpg": "image/jpeg", ".png": "image/png"}
IMAGE_SIGNATURES = ((b"\xff\xd8\xff", ".jpg"), (b"\x89PNG\r\n\x1a\n", ".png"))

CSP = (
    "default-src 'self'; script-src 'self'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
    "img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)
UPLOAD_CSP = "default-src 'none'; sandbox"


# --- request plumbing ----------------------------------------------------------


class HttpError(Exception):
    def __init__(self, status: int, message: str, headers: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.status, self.message, self.headers = status, message, headers or {}


@dataclass
class Reply:
    data: Any
    status: int = 200
    headers: dict[str, str] = field(default_factory=dict)


@dataclass
class Context:
    app: "App"
    conn: sqlite3.Connection
    query: dict[str, str]
    params: dict[str, str]
    body: dict[str, Any]
    is_owner: bool
    token: str | None
    client_ip: str
    secure: bool
    files_to_delete: list[str] = field(default_factory=list)  # removed from disk after the DB commit

    @property
    def id(self) -> int:
        return int(self.params["id"])


@dataclass(frozen=True)
class Route:
    method: str
    pattern: re.Pattern[str]
    handler: Callable[[Context], Any]
    owner_only: bool
    max_body: int
    touch_session: bool = True  # False for background polling so it cannot keep a session alive


ROUTES: list[Route] = []


def route(method: str, pattern: str, *, owner: bool = False, max_body: int = config.MAX_JSON_BYTES, touch: bool = True):
    def decorator(fn: Callable[[Context], Any]) -> Callable[[Context], Any]:
        ROUTES.append(Route(method, re.compile(pattern), fn, owner, max_body, touch))
        return fn

    return decorator


class App:
    """State shared by all requests of one server instance."""

    def __init__(self, db_path: Path | str, uploads_dir: Path | str, sessions: SessionManager | None = None) -> None:
        self.db_path = Path(db_path)
        self.uploads_dir = Path(uploads_dir)
        self.sessions = sessions or SessionManager()

    def allowed_host(self, header: str) -> bool:
        """Reject unexpected Host headers (DNS-rebinding defence). IPs, localhost and LAN names are fine."""
        try:
            hostname = (urlsplit("//" + header.strip()).hostname or "").lower()
        except ValueError:
            return False
        if not hostname:
            return False
        if hostname == "localhost" or (hostname.endswith(".local") and HOST_LABEL.match(hostname[:-6] or "-")):
            return True
        try:
            ipaddress.ip_address(hostname)
            return True
        except ValueError:
            return "." not in hostname and bool(HOST_LABEL.match(hostname))

    def remove_uploads(self, names: list[str]) -> None:
        for name in names:
            if UPLOAD_NAME.fullmatch(name):
                (self.uploads_dir / name).unlink(missing_ok=True)


def decode_image(data_url: Any) -> tuple[bytes, str]:
    """Validate an uploaded photo by content (not by the client's claim)."""
    if not isinstance(data_url, str) or not data_url.startswith(("data:image/jpeg;base64,", "data:image/png;base64,")):
        raise ValidationError("Vigane pildifail")
    payload = data_url.split(",", 1)[1]
    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError):
        raise ValidationError("Vigane pildifail") from None
    if len(raw) > config.MAX_PHOTO_BYTES:
        raise HttpError(413, "Foto on liiga suur (max 6 MB)")
    for signature, extension in IMAGE_SIGNATURES:
        if raw.startswith(signature):
            return raw, extension
    raise ValidationError("Lubatud on ainult JPEG ja PNG")


# --- routes: session ---------------------------------------------------------------


def _me(ctx: Context) -> dict[str, Any]:
    payload: dict[str, Any] = {"role": "owner" if ctx.is_owner else "worker"}
    if ctx.is_owner:
        payload["pin_is_default"] = services.settings.pin_is_default(ctx.conn)
    return payload


def _cookie(token: str, *, secure: bool, clear: bool = False) -> str:
    parts = [f"{config.SESSION_COOKIE}={'' if clear else token}", "HttpOnly", "SameSite=Strict", "Path=/"]
    if clear:
        parts.append("Max-Age=0")
    if secure:
        parts.append("Secure")
    return "; ".join(parts)


@route("GET", r"/api/me", touch=False)
def get_me(ctx: Context) -> Any:
    return _me(ctx)


@route("POST", r"/api/login")
def login(ctx: Context) -> Any:
    sessions = ctx.app.sessions
    wait = sessions.lock_remaining(ctx.client_ip)
    if wait:
        raise HttpError(429, f"Liiga palju katseid. Proovi uuesti {ceil(wait / 60)} min pärast.", {"Retry-After": str(wait)})
    pin = ctx.body.get("pin")
    ok = verify_pin(pin if isinstance(pin, str) else "", services.settings.get_pin_hash(ctx.conn))
    if not ok:
        sessions.register_failure(ctx.client_ip)
        raise HttpError(401, "Vale PIN-kood")
    sessions.register_success(ctx.client_ip)
    token = sessions.create()
    ctx.is_owner = True
    return Reply(_me(ctx), headers={"Set-Cookie": _cookie(token, secure=ctx.secure)})


@route("POST", r"/api/logout")
def logout(ctx: Context) -> Any:
    ctx.app.sessions.destroy(ctx.token)
    return Reply({"role": "worker"}, headers={"Set-Cookie": _cookie("", secure=ctx.secure, clear=True)})


@route("GET", r"/api/bootstrap")
def bootstrap(ctx: Context) -> Any:
    return {
        "today": date.today().isoformat(),
        "settings": services.settings.get_settings(ctx.conn, owner=ctx.is_owner),
        **_me(ctx),
    }


# --- routes: settings & reports (owner) ----------------------------------------------


@route("GET", r"/api/settings")
def get_settings(ctx: Context) -> Any:
    return services.settings.get_settings(ctx.conn, owner=ctx.is_owner)


@route("PUT", r"/api/settings", owner=True)
def put_settings(ctx: Context) -> Any:
    services.settings.update_settings(ctx.conn, ctx.body)
    return services.settings.get_settings(ctx.conn, owner=True)


@route("GET", r"/api/reports", owner=True)
def get_report(ctx: Context) -> Any:
    today = date.today().isoformat()
    return services.reports.get_report(ctx.conn, ctx.query.get("from", today), ctx.query.get("to", today))


@route("GET", r"/api/stats", owner=True)
def get_stats(ctx: Context) -> Any:
    return services.reports.get_statistics(ctx.conn, ctx.query.get("days", "14"))  # type: ignore[arg-type]


@route("POST", r"/api/reset", owner=True)
def reset(ctx: Context) -> Any:
    ctx.files_to_delete += services.orders.reset_all_data(ctx.conn)
    return {"ok": True}


# --- routes: clients & vehicles -------------------------------------------------------


@route("GET", r"/api/clients")
def get_clients(ctx: Context) -> Any:
    return services.catalog.search_clients(ctx.conn, ctx.query.get("q", ""))


@route("GET", r"/api/vehicles")
def get_vehicles(ctx: Context) -> Any:
    return services.catalog.search_vehicles(ctx.conn, ctx.query.get("q", ""))


@route("GET", r"/api/vehicles/(?P<id>\d{1,9})")
def get_vehicle(ctx: Context) -> Any:
    return services.catalog.get_vehicle_detail(ctx.conn, ctx.id)


@route("PUT", r"/api/vehicles/(?P<id>\d{1,9})")
def put_vehicle(ctx: Context) -> Any:
    return services.catalog.update_vehicle(ctx.conn, ctx.id, ctx.body)


@route("DELETE", r"/api/vehicles/(?P<id>\d{1,9})", owner=True)
def delete_vehicle(ctx: Context) -> Any:
    ctx.files_to_delete += services.catalog.delete_vehicle(ctx.conn, ctx.id)
    return {"ok": True}


# --- routes: orders -----------------------------------------------------------------------


@route("GET", r"/api/orders")
def get_orders(ctx: Context) -> Any:
    q = ctx.query
    return services.orders.list_orders(
        ctx.conn, date=q.get("date"), date_from=q.get("from"), date_to=q.get("to"), status=q.get("status")
    )


@route("POST", r"/api/orders")
def post_order(ctx: Context) -> Any:
    return Reply(services.orders.create_order(ctx.conn, ctx.body), status=201)


@route("GET", r"/api/orders/(?P<id>\d{1,9})")
def get_order(ctx: Context) -> Any:
    return services.orders.get_order(ctx.conn, ctx.id)


@route("PUT", r"/api/orders/(?P<id>\d{1,9})")
def put_order(ctx: Context) -> Any:
    return services.orders.update_order(ctx.conn, ctx.id, ctx.body)


@route("DELETE", r"/api/orders/(?P<id>\d{1,9})")
def delete_order(ctx: Context) -> Any:
    ctx.files_to_delete += services.orders.delete_order(ctx.conn, ctx.id)
    return {"ok": True}


@route("POST", r"/api/orders/(?P<id>\d{1,9})/checkout")
def checkout(ctx: Context) -> Any:
    return services.orders.checkout_order(ctx.conn, ctx.id, ctx.body)


@route("POST", r"/api/orders/(?P<id>\d{1,9})/works")
def post_work(ctx: Context) -> Any:
    return Reply(services.orders.add_work(ctx.conn, ctx.id, ctx.body), status=201)


@route("POST", r"/api/orders/(?P<id>\d{1,9})/parts")
def post_part(ctx: Context) -> Any:
    return Reply(services.orders.add_part(ctx.conn, ctx.id, ctx.body), status=201)


@route("POST", r"/api/orders/(?P<id>\d{1,9})/photos", max_body=config.MAX_PHOTO_REQUEST_BYTES)
def post_photo(ctx: Context) -> Any:
    services.orders.require_order(ctx.conn, ctx.id)
    raw, extension = decode_image(ctx.body.get("data_url"))
    filename = f"order_{ctx.id}_{uuid.uuid4().hex[:10]}{extension}"
    ctx.app.uploads_dir.mkdir(parents=True, exist_ok=True)
    target = ctx.app.uploads_dir / filename
    target.write_bytes(raw)
    try:
        record = services.orders.add_photo(ctx.conn, ctx.id, filename, str(ctx.body.get("caption", "")))
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return Reply(record, status=201)


@route("PUT", r"/api/works/(?P<id>\d{1,9})")
def put_work(ctx: Context) -> Any:
    return services.orders.update_work(ctx.conn, ctx.id, ctx.body)


@route("DELETE", r"/api/works/(?P<id>\d{1,9})")
def delete_work(ctx: Context) -> Any:
    services.orders.delete_work(ctx.conn, ctx.id)
    return {"ok": True}


@route("GET", r"/api/parts")
def get_parts(ctx: Context) -> Any:
    return services.orders.list_parts(
        ctx.conn, status=ctx.query.get("status"), only_active=ctx.query.get("active", "1") != "0"
    )


@route("PUT", r"/api/parts/(?P<id>\d{1,9})")
def put_part(ctx: Context) -> Any:
    return services.orders.update_part(ctx.conn, ctx.id, ctx.body)


@route("DELETE", r"/api/parts/(?P<id>\d{1,9})")
def delete_part(ctx: Context) -> Any:
    services.orders.delete_part(ctx.conn, ctx.id)
    return {"ok": True}


@route("DELETE", r"/api/photos/(?P<id>\d{1,9})")
def delete_photo(ctx: Context) -> Any:
    ctx.files_to_delete.append(services.orders.delete_photo(ctx.conn, ctx.id))
    return {"ok": True}


# --- HTTP handler ---------------------------------------------------------------------------


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "Autoteenindus"
    sys_version = ""  # do not advertise the Python version
    timeout = config.REQUEST_TIMEOUT_SECONDS  # drop slow/idle clients
    app: App  # injected by create_server()

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - signature from the stdlib
        log.debug("%s %s", self.address_string(), format % args)

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    # -- plumbing
    def _dispatch(self, method: str) -> None:
        try:
            self._guard(method)
            parts = urlsplit(self.path)
            if parts.path.startswith("/api/"):
                self._handle_api(method, parts.path, parts.query)
            elif method == "GET":
                self._serve_file(parts.path)
            else:
                raise HttpError(405, "Meetod pole lubatud")
        except HttpError as exc:
            self._send_json({"error": exc.message}, exc.status, exc.headers)
        except NotFound as exc:
            self._send_json({"error": str(exc)}, 404)
        except ValidationError as exc:
            self._send_json({"error": str(exc)}, 400)
        except sqlite3.IntegrityError:
            self._send_json({"error": "Andmete konflikt (kirje on juba olemas)"}, 409)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception:  # never leak internals to the client
            log.exception("Unhandled error for %s %s", method, self.path)
            self._send_json({"error": "Serveri viga"}, 500)

    def _guard(self, method: str) -> None:
        if not self.app.allowed_host(self.headers.get("Host", "")):
            raise HttpError(403, "Keelatud host")
        if method != "GET":
            if self.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
                raise HttpError(403, "Võõra saidi päring on keelatud")
            origin = self.headers.get("Origin")
            if origin and urlsplit(origin).netloc.lower() != self.headers.get("Host", "").lower():
                raise HttpError(403, "Võõra saidi päring on keelatud")

    def _session_token(self) -> str | None:
        raw = self.headers.get("Cookie")
        if not raw:
            return None
        try:
            morsel = SimpleCookie(raw).get(config.SESSION_COOKIE)
        except CookieError:
            return None
        return morsel.value if morsel else None

    def _read_body(self, route_: Route) -> dict[str, Any]:
        if self.headers.get("Transfer-Encoding"):
            raise HttpError(411, "Chunked-päringud pole toetatud")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise HttpError(400, "Vigane Content-Length") from None
        if length < 0:
            raise HttpError(400, "Vigane Content-Length")
        if length == 0:
            return {}
        if length > route_.max_body:
            self.close_connection = True
            raise HttpError(413, "Päring on liiga suur")
        if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            raise HttpError(415, "Content-Type peab olema application/json")
        return parse_json_body(self.rfile.read(length))

    def _handle_api(self, method: str, path: str, query: str) -> None:
        matched: tuple[Route, re.Match[str]] | None = None
        path_known = False
        for candidate in ROUTES:
            found = candidate.pattern.fullmatch(path)
            if found:
                path_known = True
                if candidate.method == method:
                    matched = (candidate, found)
                    break
        if not matched:
            raise HttpError(405 if path_known else 404, "Meetod pole lubatud" if path_known else "Tundmatu API aadress")
        route_, found = matched

        token = self._session_token()
        is_owner = self.app.sessions.is_owner(token, touch=route_.touch_session)
        if route_.owner_only and not is_owner:
            raise HttpError(403, "Vajalik omaniku sisselogimine")
        body = self._read_body(route_) if method != "GET" else {}

        try:
            flat_query = {k: v[0] for k, v in parse_qs(query, keep_blank_values=True, max_num_fields=20).items()}
        except ValueError:
            raise HttpError(400, "Liiga palju parameetreid") from None
        with connect(self.app.db_path) as conn:
            ctx = Context(
                app=self.app,
                conn=conn,
                query=flat_query,
                params=dict(found.groupdict()),
                body=body,
                is_owner=is_owner,
                token=token,
                client_ip=self.client_address[0],
                secure=self.headers.get("X-Forwarded-Proto", "") == "https",
            )
            result = route_.handler(ctx)
        self.app.remove_uploads(ctx.files_to_delete)  # only after a successful commit
        reply = result if isinstance(result, Reply) else Reply(result)
        self._send_json(reply.data, reply.status, reply.headers)

    # -- responses
    def _send(self, status: int, body: bytes, content_type: str, headers: dict[str, str] | None = None,
              *, csp: str = CSP, cache: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("Content-Security-Policy", csp)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, data: Any, status: int = 200, headers: dict[str, str] | None = None) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8", headers)

    def _serve_file(self, raw_path: str) -> None:
        relative = unquote(raw_path).lstrip("/") or "index.html"
        if relative.startswith("uploads/"):
            name = relative[len("uploads/"):]
            target = self.app.uploads_dir / name if UPLOAD_NAME.fullmatch(name) else None
            if target and target.is_file():
                self._send(
                    200, target.read_bytes(), UPLOAD_TYPES[target.suffix], {"Content-Disposition": "inline"},
                    csp=UPLOAD_CSP, cache="private, max-age=300",
                )
                return
            raise HttpError(404, "Faili ei leitud")

        if "\x00" in relative:
            raise HttpError(404, "Faili ei leitud")
        root = config.STATIC_DIR.resolve()
        try:
            target = (root / relative).resolve()
        except (OSError, ValueError):
            raise HttpError(404, "Faili ei leitud") from None
        content_type = STATIC_TYPES.get(target.suffix.lower())
        if not (content_type and target.is_relative_to(root) and target.is_file()):
            raise HttpError(404, "Faili ei leitud")
        self._send(200, target.read_bytes(), content_type, cache="no-cache")


class AppServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows SO_REUSEADDR lets a second process bind the same port and silently steal traffic.
    allow_reuse_address = os.name != "nt"

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def create_server(
    host: str = config.DEFAULT_HOST,
    port: int = config.DEFAULT_PORT,
    db_path: Path | str = config.DB_PATH,
    uploads_dir: Path | str = config.UPLOADS_DIR,
    sessions: SessionManager | None = None,
) -> AppServer:
    init_db(db_path)
    app = App(db_path, uploads_dir, sessions)
    handler = type("BoundRequestHandler", (RequestHandler,), {"app": app})
    return AppServer((host, port), handler)


def get_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))  # no packet is sent; selects the outgoing interface
            return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    local_only = "--local-only" in sys.argv
    host = "127.0.0.1" if local_only else config.DEFAULT_HOST
    port = config.DEFAULT_PORT
    try:
        server = create_server(host, port)
    except OSError as exc:
        print(f"Port {port} on hõivatud või keelatud ({exc}). Sulge teine programm või määra AUTOSERVICE_PORT.")
        raise SystemExit(1) from None

    print("=" * 60)
    print("  Autoteenindus on käivitatud!")
    print(f"  Selles arvutis:      http://localhost:{port}")
    if not local_only:
        print(f"  Telefonist (Wi-Fi):  http://{get_local_ip()}:{port}")
        print("  NB! Ära ava seda porti internetti (ruuteris port forward).")
    print("  Sulgemiseks sulge see aken või vajuta Ctrl+C")
    print("=" * 60)
    if config.FROZEN:
        threading.Timer(0.8, lambda: webbrowser.open(f"http://localhost:{port}")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer peatatud.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
