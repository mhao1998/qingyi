"""5180 统一网关：静态原型 + /admin 管理台 + /api 代理到 MCP 平台。

访问：
- http://localhost:5180/agents.html  静态原型入口
- http://localhost:5180/admin/       MCP 管理台（构建产物）
- /api/*                            转发到 http://127.0.0.1:8190
"""

from __future__ import annotations

import mimetypes
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
PROTOTYPE = (ROOT / "prototype" / "selection-ops").resolve()
ADMIN_DIST = (ROOT / "mcp-platform" / "admin-web" / "dist").resolve()
UPSTREAM = "http://127.0.0.1:8190"


class GatewayHandler(BaseHTTPRequestHandler):
    server_version = "YFGateway/1.0"

    def log_message(self, fmt, *args):  # noqa: A003
        print("%s - %s" % (self.address_string(), fmt % args))

    def _send_file(self, path: Path) -> bool:
        if not path.is_file():
            return False
        data = path.read_bytes()
        content_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if path.suffix.lower() in {".html", ".js", ".css"}:
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")
        self.end_headers()
        self.wfile.write(data)
        return True

    def _safe_admin_file(self, rel: str) -> Path | None:
        target = (ADMIN_DIST / rel).resolve()
        if target == ADMIN_DIST or ADMIN_DIST in target.parents:
            return target
        return None

    def _serve_admin(self, path: str) -> None:
        rel = path[len("/admin"):].lstrip("/")
        target = self._safe_admin_file(rel or "index.html")
        if target and target.is_dir():
            target = target / "index.html"
        if target and self._send_file(target):
            return
        self._send_file(ADMIN_DIST / "index.html")

    def _proxy(self) -> None:
        parsed = urlparse(self.path)
        url = UPSTREAM + parsed.path
        if parsed.query:
            url += "?" + parsed.query
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        headers = {
            key: value
            for key, value in self.headers.items()
            if key.lower() not in ("host", "connection", "content-length", "accept-encoding")
        }
        request = urllib.request.Request(url, data=body, headers=headers, method=self.command)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                data = response.read()
                self.send_response(response.status)
                for key, value in response.headers.items():
                    if key.lower() in ("transfer-encoding", "connection", "content-length"):
                        continue
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        except urllib.error.HTTPError as exc:
            data = exc.read()
            self.send_response(exc.code)
            self.send_header("Content-Type", exc.headers.get("Content-Type", "application/json"))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except Exception as exc:  # noqa: BLE001
            data = str(exc).encode("utf-8")
            self.send_response(502)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        path = urlparse(self.path).path
        if path == "/":
            self.send_response(302)
            self.send_header("Location", "/agents.html")
            self.end_headers()
            return
        if path == "/admin":
            self.send_response(302)
            self.send_header("Location", "/admin/")
            self.end_headers()
            return
        if path.startswith("/admin/"):
            self._serve_admin(path)
            return
        if path.startswith("/api/"):
            self._proxy()
            return
        relative = path.lstrip("/")
        target = (PROTOTYPE / relative).resolve()
        if target == PROTOTYPE or PROTOTYPE in target.parents:
            if self._send_file(target):
                return
        self.send_response(404)
        self.end_headers()

    def do_POST(self):  # noqa: N802
        if urlparse(self.path).path.startswith("/api/"):
            self._proxy()
            return
        self.send_response(405)
        self.end_headers()

    do_PUT = do_POST
    do_PATCH = do_POST
    do_DELETE = do_POST


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 5180), GatewayHandler)
    print("YF gateway: http://localhost:5180/agents.html  /admin/  /api -> 8190")
    server.serve_forever()
