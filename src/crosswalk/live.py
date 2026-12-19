"""Live server for the 3D simulator (sim3d/): one command, then open the browser.

    python -m crosswalk.live            # http://127.0.0.1:8770
    python -m crosswalk.live --port 9000 --no-browser

Serves the sim3d app, the replay logs in results/logs/, and a WebSocket at /ws
that streams simulation ticks. The browser owns the clock: it asks for ticks up
to its playhead plus a short lookahead, so pause, slow motion and scrubbing
happen in the browser while the simulator and controllers run unchanged.

WebSocket messages (JSON):
  browser -> server
    {"op": "start", "scenario": "commute_peak", "controllers": ["fixed", "adaptive_A"], "profile": "KR", "seed": 1}
    {"op": "need", "until": 123.4}            # simulate up to this time
    {"op": "inject", "kind": "slow_walker", "side": 0}   # kinds: crosswalk.sim.live.INJECT
  server -> browser
    {"type": "meta", "sims": [meta, ...]}
    {"type": "ticks", "data": [[tick_sim0, tick_sim1], ...]}
    {"type": "injected", "ids": [...], "t": 12.3}
    {"type": "error", "message": "..."}

Standard library only (http.server and a minimal RFC 6455 WebSocket).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import mimetypes
import struct
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from crosswalk.controller import CONTROLLERS
from crosswalk.sim import load_profiles, load_scenarios
from crosswalk.sim.live import INJECT, LiveSession

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "sim3d"
LOGS = ROOT / "results" / "logs"
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_FRAME = 1 << 20
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")


# ---------------------------------------------------------------- websocket
def accept_key(key: str) -> str:
    return base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()


def encode_frame(payload: bytes, opcode: int = 0x1) -> bytes:
    n = len(payload)
    head = bytes([0x80 | opcode])
    if n < 126:
        head += bytes([n])
    elif n < 1 << 16:
        head += bytes([126]) + struct.pack(">H", n)
    else:
        head += bytes([127]) + struct.pack(">Q", n)
    return head + payload


def read_frame(rfile) -> tuple[int, bytes] | None:
    """One client frame (masked, per RFC 6455). Returns (opcode, payload), or None on EOF."""
    h = rfile.read(2)
    if len(h) < 2:
        return None
    opcode, masked, n = h[0] & 0x0F, h[1] & 0x80, h[1] & 0x7F
    if n == 126:
        n = struct.unpack(">H", rfile.read(2))[0]
    elif n == 127:
        n = struct.unpack(">Q", rfile.read(8))[0]
    if n > MAX_FRAME:
        return None
    mask = rfile.read(4) if masked else b"\0\0\0\0"
    data = bytearray(rfile.read(n))
    for i in range(len(data)):
        data[i] ^= mask[i % 4]
    return opcode, bytes(data)


# ---------------------------------------------------------------- handler
class Handler(BaseHTTPRequestHandler):
    server_version = "BuldakLive/1"

    def log_message(self, fmt, *args):  # quiet
        pass

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path == "/ws" and self.headers.get("Upgrade", "").lower() == "websocket":
            return self._websocket()
        if path in ("/", "/index.html"):
            return self._file(APP / "index.html")
        if path == "/api/scenarios":
            cfg = load_scenarios()
            names = cfg["core"] + cfg["stretch"]
            return self._json({"scenarios": [{"name": n, "length_m": float(cfg["scenarios"][n].get(
                "length_m", cfg["defaults"]["length_m"]))} for n in names],
                "controllers": CONTROLLERS, "profiles": list(load_profiles()), "inject": list(INJECT)})
        if path == "/api/logs":
            files = sorted(p.name for p in LOGS.glob("*.json")) if LOGS.exists() else []
            return self._json({"logs": files})
        if path.startswith("/logs/"):
            return self._file(LOGS / path[len("/logs/"):], root=LOGS)
        return self._file(APP / path.lstrip("/"), root=APP)

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, f: Path, root: Path = APP):
        try:
            f = f.resolve()
            f.relative_to(root.resolve())
        except (ValueError, OSError):
            return self._json({"error": "not found"}, 404)
        if not f.is_file():
            return self._json({"error": "not found"}, 404)
        body = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(f.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    # -------------------------------------------------------------- live session
    def _websocket(self):
        key = self.headers.get("Sec-WebSocket-Key", "")
        self.send_response(101, "Switching Protocols")
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept_key(key))
        self.end_headers()
        self.wfile.flush()
        self.close_connection = True
        session: LiveSession | None = None
        while True:
            frame = read_frame(self.rfile)
            if frame is None:
                return
            opcode, data = frame
            if opcode == 0x8:
                self._send(b"", 0x8)
                return
            if opcode == 0x9:
                self._send(data, 0xA)
                continue
            if opcode != 0x1:
                continue
            try:
                msg = json.loads(data)
                session = self._handle(msg, session)
            except Exception as e:  # report and keep the connection
                self._send_json({"type": "error", "message": f"{type(e).__name__}: {e}"})

    def _handle(self, msg: dict, session: LiveSession | None) -> LiveSession | None:
        op = msg.get("op")
        if op == "start":
            ctrls = [c for c in msg.get("controllers", ["adaptive_A"]) if c in CONTROLLERS] or ["adaptive_A"]
            session = LiveSession(msg.get("scenario", "commute_peak"), ctrls, msg.get("profile", "KR"),
                                  int(msg.get("seed", 1)))
            self._send_json({"type": "meta", "sims": [s.meta for s in session.sims]})
        elif op == "need" and session is not None:
            ticks = session.step_until(float(msg["until"]))
            if ticks:
                self._send_json({"type": "ticks", "data": ticks})
        elif op == "inject" and session is not None:
            kind = msg.get("kind", "slow_walker")
            if kind not in INJECT:
                raise ValueError(f"unknown kind {kind!r}")
            ids = session.inject(kind, 1 if int(msg.get("side", 0)) else 0)
            self._send_json({"type": "injected", "ids": ids, "t": session.t, "kind": kind})
        return session

    def _send_json(self, obj):
        self._send(json.dumps(obj, separators=(",", ":")).encode())

    def _send(self, payload: bytes, opcode: int = 0x1):
        self.wfile.write(encode_frame(payload, opcode))
        self.wfile.flush()


def serve(port: int = 8770, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    return httpd


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Live 3D crosswalk simulator")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)
    httpd = serve(a.port, a.host)
    url = f"http://{a.host}:{a.port}/"
    print(f"3D simulator at {url}  (Ctrl+C to stop)", flush=True)
    if not a.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
