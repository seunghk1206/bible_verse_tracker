"""HTTP servers for the main UI (default :8000) and admin UI (default :8001).

Standard-library only: ThreadingHTTPServer + Server-Sent Events for live
updates, so there is nothing extra to install to use the web interface.
"""

from __future__ import annotations

import json
import queue
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ..state import AppState

_STATIC = Path(__file__).resolve().parent / "static"


class _Handler(BaseHTTPRequestHandler):
    state: AppState  # set on subclass
    role: str = "main"  # or "admin"
    protocol_version = "HTTP/1.1"

    # --------------------------------------------------------------- plumbing

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def _send_json(self, obj, code: int = 200) -> None:
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, name: str) -> None:
        path = _STATIC / name
        if not path.exists():
            self._send_json({"error": f"missing static file {name}"}, 404)
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    # ------------------------------------------------------------------ SSE

    def _serve_events(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

        def _emit(event: dict) -> None:
            self.wfile.write(f"data: {json.dumps(event)}\n\n".encode("utf-8"))
            self.wfile.flush()

        q = self.state.subscribe()
        try:
            _emit({"type": "snapshot", "snapshot": self.state.snapshot()})
            while True:
                try:
                    event = q.get(timeout=15)
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                    continue
                _emit(event)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.state.unsubscribe(q)

    # ---------------------------------------------------------------- routes

    def do_GET(self) -> None:
        url = urlparse(self.path)
        params = parse_qs(url.query)
        try:
            if url.path == "/":
                self._send_html("admin.html" if self.role == "admin" else "index.html")
            elif url.path == "/api/events":
                self._serve_events()
            elif url.path == "/api/state":
                self._send_json(self.state.snapshot())
            elif url.path == "/api/match":
                q = (params.get("q") or [""])[0]
                self._send_json(self.state.match_text(q))
            elif url.path == "/api/admin/state" and self.role == "admin":
                self._send_json(self.state.admin_snapshot())
            else:
                self._send_json({"error": "not found"}, 404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            traceback.print_exc()
            self._send_json({"error": "internal error"}, 500)

    def do_POST(self) -> None:
        if self.role != "admin":
            self._send_json({"error": "admin API lives on the admin port"}, 403)
            return
        url = urlparse(self.path)
        try:
            body = self._read_body()
            if url.path == "/api/admin/settings":
                self._send_json(self.state.apply_settings(body))
            elif url.path == "/api/admin/listen":
                action = body.get("action")
                if action == "start":
                    self.state.start_listening()
                elif action == "stop":
                    self.state.stop_listening()
                else:
                    self._send_json({"error": "action must be 'start' or 'stop'"}, 400)
                    return
                self._send_json({"ok": True, "status": self.state.engine_status()})
            else:
                self._send_json({"error": "not found"}, 404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            traceback.print_exc()
            self._send_json({"error": str(e)}, 500)


class _QuietServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        # Browsers abandon keep-alive sockets, SSE streams, and in-flight
        # requests constantly; a peer hanging up is not an error worth a
        # traceback. Anything else still gets the default report.
        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def _make_server(state: AppState, port: int, role: str) -> ThreadingHTTPServer:
    handler = type(f"{role.title()}Handler", (_Handler,), {"state": state, "role": role})
    return _QuietServer(("0.0.0.0", port), handler)


def make_main_server(state: AppState, port: int) -> ThreadingHTTPServer:
    return _make_server(state, port, "main")


def make_admin_server(state: AppState, port: int) -> ThreadingHTTPServer:
    return _make_server(state, port, "admin")
