#!/usr/bin/env python3
"""Local body-fat photo estimate. Binds to 127.0.0.1 only."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import db
from estimate import EstimateError, estimate

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
HOST = "127.0.0.1"
PORT = 8765
MAX_BODY = 12 * 1024 * 1024

SEXES = {"female", "male", "unspecified"}


def check_profile(payload: dict) -> dict:
    sex = payload.get("sex")
    if sex not in SEXES:
        raise ValueError("Choose female, male, or unspecified.")
    try:
        age = int(payload["age"])
        height_in = float(payload["height_in"])
        weight_lb = float(payload["weight_lb"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("Age, height, and weight must be numbers.")
    if not 18 <= age <= 100:
        raise ValueError("Age must be from 18 to 100.")
    if not 48 <= height_in <= 96:
        raise ValueError("Height must be from 4 ft to 8 ft.")
    if not 70 <= weight_lb <= 500:
        raise ValueError("Weight must be from 70 to 500 lb.")
    note = payload.get("note") or ""
    if not isinstance(note, str) or len(note) > 280:
        raise ValueError("Note must be 280 characters or fewer.")
    front = payload.get("front")
    side = payload.get("side")
    for label, url in (("front", front), ("side", side)):
        if not isinstance(url, str) or not url.startswith("data:image/"):
            raise ValueError(f"Add a {label} JPEG or PNG.")
        if not (
            url.startswith("data:image/jpeg;base64,")
            or url.startswith("data:image/png;base64,")
        ):
            raise ValueError(f"The {label} photo must be a JPEG or PNG.")
        if len(url) > 6_000_000:
            raise ValueError(f"The {label} photo is too large after resize.")
    return {
        "sex": sex,
        "age": age,
        "height_in": height_in,
        "weight_lb": weight_lb,
        "note": note.strip(),
        "front": front,
        "side": side,
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        print("%s - %s" % (self.address_string(), fmt % args))

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict | list) -> None:
        self._send(
            status,
            json.dumps(payload).encode(),
            "application/json; charset=utf-8",
        )

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            self._file(STATIC / "index.html", "text/html; charset=utf-8")
            return
        if path == "/api/history":
            conn = db.connect()
            try:
                self._json(200, db.list_all(conn))
            finally:
                conn.close()
            return
        if path.startswith("/static/"):
            name = path.removeprefix("/static/")
            if "/" in name or name.startswith("."):
                self._json(404, {"error": "Not found."})
                return
            target = STATIC / name
            types = {
                ".css": "text/css; charset=utf-8",
                ".js": "text/javascript; charset=utf-8",
            }
            self._file(target, types.get(target.suffix, "application/octet-stream"))
            return
        self._json(404, {"error": "Not found."})

    def _file(self, path: Path, content_type: str) -> None:
        if not path.is_file():
            self._json(404, {"error": "Not found."})
            return
        self._send(200, path.read_bytes(), content_type)

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/estimate":
            self._json(404, {"error": "Not found."})
            return
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0 or length > MAX_BODY:
            self._json(400, {"error": "Request is empty or too large."})
            return
        try:
            payload = json.loads(self.rfile.read(length))
            profile = check_profile(payload)
        except (json.JSONDecodeError, ValueError) as exc:
            self._json(400, {"error": str(exc) or "Could not read the form."})
            return
        try:
            result = estimate(profile["front"], profile["side"], profile)
        except EstimateError as exc:
            self._json(502, {"error": str(exc)})
            return
        except Exception:
            self._json(502, {"error": "The estimate request failed."})
            return
        saved = {
            **{k: profile[k] for k in ("sex", "age", "height_in", "weight_lb", "note")},
            **result,
        }
        conn = db.connect()
        try:
            row = db.insert(conn, saved)
        finally:
            conn.close()
        self._json(200, row)

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        prefix = "/api/history/"
        if not path.startswith(prefix) or not path.removeprefix(prefix).isdigit():
            self._json(404, {"error": "Not found."})
            return
        estimate_id = int(path.removeprefix(prefix))
        conn = db.connect()
        try:
            removed = db.delete(conn, estimate_id)
        finally:
            conn.close()
        if not removed:
            self._json(404, {"error": "That estimate is already gone."})
            return
        self._json(200, {"ok": True})


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Body fat estimate at http://{HOST}:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
