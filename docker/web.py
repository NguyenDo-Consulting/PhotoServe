"""Dashboard server: serves the files in public/ plus a small JSON API."""
import json
import mimetypes
import os
import ssl
import threading
from functools import lru_cache
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote

import auth
import config
import frame
import likes
import nas
import photos
import settings

PUBLIC_DIR = (Path(__file__).parent / "public").resolve()
MAX_BODY = 64 * 1024
CERT_DIR = Path(config.DATA_DIR) / "cert"  # Created by make-cert.sh
SETTINGS_PAGES = ("/config.html", "/nas.html", "/password.html")
SETTINGS_APIS = ("/api/settings", "/api/nas", "/api/nas/test", "/api/nas/password")
COOKIE = "photoserve_session"


@lru_cache(maxsize=2)  # The current and next photos
def _render_preview(raw: bytes) -> bytes:
    return photos.bin_to_jpeg(raw)


class DashboardHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = unquote(self.path.split("?", 1)[0])
        # /preview.jpg and /original take ?id= to choose the current or next photo.
        photo_id = parse_qs(self.path.partition("?")[2]).get("id", [""])[0]
        redirect = self._sign_in_redirect(path)
        if redirect:
            self._send(302, headers={"Location": redirect, "Cache-Control": "no-store"})
        elif path in SETTINGS_APIS and not auth.signed_in(self._token()):
            self._send_signed_out()
        elif path in ("/api/status", "/status"):  # /status is the old address
            self._send_json(frame.get_status())
        elif path == "/api/settings":
            self._send_json(settings.get())
        elif path == "/api/nas":
            self._send_json(nas.get_public())
        elif path == "/api/nas/password":  # Only asked for while the peek button is held
            self._send_json({"password": nas.get().password})
        elif path == "/api/password":
            self._send_json({"is_set": auth.is_set()})
        elif path == "/preview.jpg":
            self._send_preview(photo_id)
        elif path == "/original":
            self._send_original(photo_id)
        else:
            self._send_public_file(path)

    def _token(self) -> str:
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(COOKIE)
        except CookieError:
            return ""
        return cookie.value if cookie else ""

    def _sign_in_redirect(self, path: str) -> str | None:
        """Where to go instead when a settings page needs a password first."""
        if path not in (*SETTINGS_PAGES, "/login.html"):
            return None
        if not auth.is_set():
            return None if path == "/password.html" else "/password.html"  # Create one first
        if path == "/login.html" or auth.signed_in(self._token()):
            return None
        return f"/login.html?next={path}"

    def _send_signed_out(self):
        self._send_json({"error": "You've been signed out. Reload the page to sign in again"}, 401)

    def _sign_in(self, data):
        """Handles both signing in and setting the password. Either one starts a new session."""
        data = data if isinstance(data, dict) else {}
        try:
            if self.path == "/api/login":
                token = auth.sign_in(data.get("password"))
            else:
                token = auth.set_password(data.get("old"), data.get("new"), data.get("verify"), self._token())
                print("[WEB] Settings password saved")
        except auth.AuthError as e:
            self._send_json({"error": str(e)}, 403)
        except OSError as e:
            print(f"[WEB] Could not save the password: {e}")
            self._send_json({"error": "Could not save the password"}, 500)
        else:
            # Scripts can't read this cookie and other websites can't use it.
            self._send_json({}, cookie=f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict")

    def _read_json(self):
        # Requiring JSON stops other websites from quietly posting to this server.
        if self.headers.get_content_type() != "application/json":
            raise ValueError("Content-Type must be application/json")
        length = int(self.headers.get("Content-Length", 0))
        if not 0 < length <= MAX_BODY:
            raise ValueError("Missing or oversized request body")
        return json.loads(self.rfile.read(length))

    def do_POST(self):
        try:
            data = self._read_json()
        except ValueError as e:
            self._send_json({"error": str(e)}, 400)
            return
        if self.path in ("/api/login", "/api/password"):
            self._sign_in(data)
            return
        if self.path in SETTINGS_APIS and not auth.signed_in(self._token()):
            self._send_signed_out()
            return
        if self.path == "/api/nas/test":
            try:
                self._send_json({"protocol": nas.test(data)})
            except ValueError as e:
                self._send_json({"error": str(e)}, 400)
            return
        if self.path == "/api/next/another":
            frame.pick_another()
        elif self.path == "/api/next/cancel":
            frame.cancel_show_next()
        elif self.path == "/api/next/show":
            if not frame.set_show_next(data.get("id") if isinstance(data, dict) else None):
                self._send_json({"error": "That photo is no longer up next"}, 409)
                return
        elif self.path == "/api/like":
            if not self._save_like(data):
                return
        else:
            self._send_json({"error": "Not found"}, 404)
            return
        self._send_json(frame.get_status())

    def _save_like(self, data) -> bool:
        """Returns False if an error response was sent."""
        photo_id = data.get("id") if isinstance(data, dict) else None
        liked = data.get("liked") if isinstance(data, dict) else None
        if not isinstance(photo_id, str) or not photo_id or not isinstance(liked, bool):
            self._send_json({"error": "Needs id and liked (true/false)"}, 400)
            return False
        photo = frame.get_photo(photo_id)
        if not photo:
            self._send_json({"error": "That photo is no longer on the dashboard"}, 409)
            return False
        try:
            likes.set_liked(photo.path, liked)
        except OSError as e:
            print(f"[WEB] Could not save like: {e}")
            self._send_json({"error": "Could not save the like"}, 500)
            return False
        return True

    def do_PUT(self):
        if self.path not in ("/api/settings", "/api/nas"):
            self._send_json({"error": "Not found"}, 404)
            return
        try:
            data = self._read_json()
            if not auth.signed_in(self._token()):
                self._send_signed_out()
                return
            if self.path == "/api/nas":
                nas.save(data)
                frame.pick_another()  # The photo up next may be from the old folders
                saved = nas.get_public()
            else:
                saved = settings.save(data)
        except ValueError as e:
            self._send_json({"error": str(e)}, 400)
        except OSError as e:
            print(f"[WEB] Could not save settings: {e}")
            self._send_json({"error": "Could not write the settings file"}, 500)
        else:
            print("[WEB] Settings saved")
            self._send_json(saved)

    def _send(self, code: int, body: bytes = b"", content_type: str = "text/plain", headers: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, data, code: int = 200, cookie: str = ""):
        headers = {"Cache-Control": "no-store"}
        if cookie:
            headers["Set-Cookie"] = cookie
        self._send(code, json.dumps(data, indent=2).encode("utf-8"), "application/json", headers)

    def _send_preview(self, photo_id: str):
        photo = frame.get_photo(photo_id)
        if photo:
            self._send(200, _render_preview(photo.raw), "image/jpeg", {"Cache-Control": "no-store"})
        else:
            self._send(404)

    def _send_original(self, photo_id: str):
        photo = frame.get_photo(photo_id)
        if not photo:
            self._send(404)
            return
        path = photo.path
        try:
            raw = photos.fetch_original(path)
        except Exception as e:
            print(f"[WEB] Could not fetch original: {e}")
            self._send(502)
            return
        content_type = mimetypes.guess_type(path)[0] or "image/jpeg"
        filename = quote(os.path.basename(path))
        self._send(200, raw, content_type, {"Content-Disposition": f"inline; filename*=UTF-8''{filename}"})

    def _send_public_file(self, path: str):
        try:
            file = (PUBLIC_DIR / (path.lstrip("/") or "index.html")).resolve()
            # Never serve anything outside public/
            if not file.is_relative_to(PUBLIC_DIR) or not file.is_file():
                self._send(404)
                return
            body = file.read_bytes()
        except (OSError, ValueError):
            self._send(404)
            return
        content_type = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        if content_type.startswith("text/"):
            content_type += "; charset=utf-8"
        self._send(200, body, content_type, {"Cache-Control": "no-cache"})

    def log_message(self, format, *args):
        pass


class HTTPSServer(ThreadingHTTPServer):
    def __init__(self, address, handler, context: ssl.SSLContext):
        self._context = context
        super().__init__(address, handler)

    def finish_request(self, request, client_address):
        # Runs in the connection's own thread, so a stalled phone can't block the others.
        request.settimeout(30)
        try:
            request = self._context.wrap_socket(request, server_side=True)
        except OSError:  # Includes phones that don't trust the certificate
            return
        with request:
            super().finish_request(request, client_address)


def _start_https():
    cert, key = CERT_DIR / "photoserve.crt", CERT_DIR / "photoserve.key"
    if not cert.exists():
        print("[WEB] HTTPS is off: no certificate (see readme.md)")
        return
    try:
        context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        context.load_cert_chain(cert, key)
        server = HTTPSServer(("0.0.0.0", config.HTTPS_PORT), DashboardHandler, context)
    except OSError as e:
        print(f"[WEB] HTTPS is off: could not use the certificate: {e}")
        return
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"[WEB] Dashboard also on HTTPS port {config.HTTPS_PORT}")


def start_dashboard():
    server = ThreadingHTTPServer(("0.0.0.0", config.WEB_PORT), DashboardHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"[WEB] Status dashboard listening on port {config.WEB_PORT}")
    _start_https()
