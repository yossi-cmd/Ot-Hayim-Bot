from __future__ import annotations

import json
import socket
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image

from otbot.compress import compress_webp
from otbot.config import figma_file_key, figma_port


class _BridgeState:
    def __init__(self, job: dict, images: dict[str, Path]) -> None:
        self.job = job
        self.images = images
        self.exports: dict[str, bytes] = {}
        self.error: str | None = None
        self.plugin_connected = threading.Event()
        self.done = threading.Event()


def _handler_class(state: _BridgeState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            return

        def end_headers(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            super().end_headers()

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self.end_headers()

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path == "/job":
                body = json.dumps(state.job).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)
                return
            if path in ("/image/profile", "/image/handwriting"):
                key = path.rsplit("/", 1)[-1]
                data = state.images[key].read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length) if length else b""
            if path.startswith("/export/") and path != "/export/done":
                name = path.rsplit("/", 1)[-1]
                state.exports[name] = body
                self.send_response(204)
                self.end_headers()
                return
            if path == "/hello":
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    payload = {}
                expected = str(state.job.get("fileKey") or "")
                actual = str(payload.get("fileKey") or "")
                if expected and actual and actual != expected:
                    state.error = (
                        f"הפלאגין רץ על קובץ שגוי ({actual}). "
                        f"פתחו את הקובץ {expected} והריצו שוב את הפלאגין."
                    )
                    state.done.set()
                    self.send_response(409)
                    self.end_headers()
                    return
                state.plugin_connected.set()
                self.send_response(204)
                self.end_headers()
                return
            if path == "/export/done":
                state.done.set()
                self.send_response(204)
                self.end_headers()
                return
            if path == "/error":
                try:
                    state.error = json.loads(body.decode("utf-8")).get("message") or "שגיאה בפיגמה"
                except json.JSONDecodeError:
                    state.error = body.decode("utf-8", "replace") or "שגיאה בפיגמה"
                state.done.set()
                self.send_response(204)
                self.end_headers()
                return
            self.send_response(404)
            self.end_headers()

    return Handler


def open_figma_desktop(file_key: str) -> None:
    subprocess.run(["open", f"figma://file/{file_key}"], check=False)


class _LocalServer(ThreadingHTTPServer):
    """Listen on both IPv4 and IPv6 so http://localhost reaches the bridge."""

    address_family = socket.AF_INET6

    def server_bind(self) -> None:
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


def _bind_server(port: int, handler):
    try:
        return _LocalServer(("::", port), handler)
    except OSError:
        return ThreadingHTTPServer(("127.0.0.1", port), handler)


def site_filename(person_name: str, label: str, suffix: str) -> str:
    name = str(person_name or "").split(" - ")[0].strip() or "ללא שם"
    return f"{name} {label}.{suffix}"


def write_raw(raw_dir: Path, name: str, state: _BridgeState) -> Path:
    path = raw_dir / f"{name}.png"
    path.write_bytes(state.exports[name])
    return path


def save_jpeg(source: Path, dest: Path) -> Path:
    image = Image.open(source).convert("RGB")
    dest.parent.mkdir(parents=True, exist_ok=True)
    image.save(dest, format="JPEG", quality=86, optimize=True)
    return dest


def export_from_figma(
    person_name: str,
    font_family: str,
    font_style: str,
    profile: Path,
    handwriting: Path,
    folder: Path,
    timeout: int = 1800,
) -> dict[str, Path]:
    port = figma_port()
    file_key = figma_file_key()
    print(f"פותח את קובץ הפיגמה {file_key} בדסקטופ...")
    open_figma_desktop(file_key)
    job = {
        "personName": person_name,
        "fontFamily": font_family,
        "fontStyle": font_style,
        "fileKey": file_key,
        "images": {
            "profile": f"http://localhost:{port}/image/profile",
            "handwriting": f"http://localhost:{port}/image/handwriting",
        },
        "frames": ["Cover", "Profile", "Handwriting"],
    }
    state = _BridgeState(job, {"profile": profile, "handwriting": handwriting})
    try:
        server = _bind_server(port, _handler_class(state))
    except OSError as exc:
        raise SystemExit(f"הפורט {port} תפוס. אפשר לשנות את FIGMA_BRIDGE_PORT בקובץ .env.") from exc
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    print("הגשר פתוח. אם הפלאגין כבר רץ על הקובץ הנכון — ממשיכים אוטומטית.")
    print("אחרת בפיגמה: Plugins → Development → אות חיים — ייצוא תבנית")
    print("אחרי ההתאמה לחצו «ייצוא» בתוך הפלאגין.")
    print(f"ממתין עד {timeout} שניות...")
    try:
        if state.plugin_connected.wait(8):
            print("הפלאגין מחובר לקובץ הנכון.")
        else:
            print("ממתין לפתיחת הפלאגין בפיגמה...")
        if not state.done.wait(timeout):
            raise SystemExit("הזמן לייצוא מפיגמה נגמר. הריצו את הפלאגין כשהתבנית פתוחה ולחצו ייצוא.")
        if state.error:
            raise SystemExit(state.error)
        missing = [name for name in ("cover", "profile", "handwriting") if name not in state.exports]
        if missing:
            raise SystemExit("פיגמה לא החזירה: " + ", ".join(missing))
        out = folder / "לאתר"
        raw_dir = out / ".figma-export"
        raw_dir.mkdir(parents=True, exist_ok=True)
        saved: dict[str, Path] = {}
        cover_raw = raw_dir / "cover.png"
        cover_raw.write_bytes(state.exports["cover"])
        saved["cover"] = compress_webp(cover_raw, out / site_filename(person_name, "קאבר", "webp"), "cover")
        print(f"{saved['cover'].relative_to(folder)}: {saved['cover'].stat().st_size // 1024}KB")
        if "instagram" in state.exports:
            instagram_raw = raw_dir / "instagram.png"
            instagram_raw.write_bytes(state.exports["instagram"])
            saved["instagram"] = save_jpeg(instagram_raw, out / site_filename(person_name, "קאבר אינסטגרם", "jpg"))
            print(f"{saved['instagram'].relative_to(folder)}: {saved['instagram'].stat().st_size // 1024}KB")
        saved["profile"] = compress_webp(write_raw(raw_dir, "profile", state), out / site_filename(person_name, "פרופיל", "webp"), "profile")
        saved["handwriting"] = compress_webp(write_raw(raw_dir, "handwriting", state), out / site_filename(person_name, "כתב יד", "webp"), "handwriting")
        print(f"{saved['profile'].relative_to(folder)}: {saved['profile'].stat().st_size // 1024}KB")
        print(f"{saved['handwriting'].relative_to(folder)}: {saved['handwriting'].stat().st_size // 1024}KB")
        return saved
    finally:
        server.shutdown()
        server.server_close()
