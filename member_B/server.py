"""仅在本机运行的课设界面。浏览器不需要网络、插件或第三方库。"""
import argparse
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
from threading import Lock
import webbrowser

from member_A.errors import ProtocolError
from .live import LiveLab
from .topology import PORTS

STATIC = Path(__file__).with_name("web")
ASSETS = {"/": ("index.html", "text/html"), "/theme.css": ("theme.css", "text/css"),
          "/scene.js": ("scene.js", "text/javascript"), "/ui.js": ("ui.js", "text/javascript")}


class LocalServer(ThreadingHTTPServer):
    def __init__(self, port=0):
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.sessions = OrderedDict()
        self.lock = Lock()

    def execute(self, req):
        with self.lock:
            if req.get("action") == "open":
                key = secrets.token_urlsafe(24)
                lab = LiveLab()
                self.sessions[key] = lab
                if len(self.sessions) > 12:
                    self.sessions.popitem(last=False)
            else:
                key = req.get("session")
                if not isinstance(key, str) or key not in self.sessions:
                    raise ValueError("页面会话已失效，请刷新")
                self.sessions.move_to_end(key)
                lab = self.sessions[key]
                lab.command(req)
            data = lab.state()
            if req["action"] == "open":
                data["interfaces"] = [[p.device, p.name, p.ip, p.mac, str(p.network), p.peer, p.link]
                                      for p in PORTS.values()]
            data["session"] = key
            return json.dumps(data, ensure_ascii=False).encode()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, data=b"", mime="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            self.reply(403)
        elif self.path == "/favicon.ico":
            self.reply(204)
        elif self.path in ASSETS:
            filename, mime = ASSETS[self.path]
            self.reply(200, (STATIC / filename).read_bytes(), mime)
        else:
            self.reply(404)

    def do_POST(self):
        origin = "http://" + self.server.host
        if (self.headers.get("Host") != self.server.host or self.headers.get("Origin", origin) != origin
                or self.path != "/api" or self.headers.get_content_type() != "application/json"):
            self.reply(403)
            return
        try:
            length = int(self.headers.get("Content-Length", "-1"))
            if not 0 < length <= 16384:
                raise ValueError("请求长度异常")
            req = json.loads(self.rfile.read(length))
            if not isinstance(req, dict):
                raise ValueError("需要 JSON 对象")
            data = self.server.execute(req)
        except (ValueError, ProtocolError) as exc:
            self.reply(400, json.dumps({"error": str(exc)}).encode())
            return
        self.reply(200, data)


def main():
    parser = argparse.ArgumentParser(description="网络协议仿真系统")
    parser.add_argument("--port", type=int, default=0, help="指定本机端口，默认自动选择")
    parser.add_argument("--no-browser", action="store_true", help="只启动服务")
    parser.add_argument("--tk", action="store_true", help="启动原 Tkinter 桌面版")
    args = parser.parse_args()
    if args.tk:
        from .app import Lab
        Lab().mainloop()
        return
    with LocalServer(args.port) as server:
        url = f"http://{server.host}/"
        print(f"网络协议仿真系统  {url}\n使用期间请保留此窗口。按 Ctrl+C 停止服务。", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
