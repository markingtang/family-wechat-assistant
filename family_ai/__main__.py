"""Single-user, loopback-only manager. The embedded desktop client uses no HTTP listener."""

import argparse
import hmac
import json
import os
import secrets
import sys
import webbrowser
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .providers import Problem
from .service import FamilyService
from .store import Store
from .vault import default_data_path, VaultError

ASSETS = {
    "/": ("index.html", "text/html"),
    "/panel.css": ("panel.css", "text/css"),
    "/panel.js": ("panel.js", "text/javascript"),
    "/standalone.js": ("standalone.js", "text/javascript"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
}


class UI(BaseHTTPRequestHandler):
    server_version = "Family"
    sys_version = ""

    def log_message(self, *args):
        pass

    def setup(self):
        self.request.settimeout(12)
        super().setup()

    def respond(self, code, body=b"", mime="text/plain"):
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self'; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host or self.path not in ASSETS:
            return self.respond(404)
        name, mime = ASSETS[self.path]
        return self.respond(200, (Path(__file__).parent / "web" / name).read_bytes(), mime)

    def do_POST(self):
        if (
            self.path != "/manage"
            or self.headers.get("Host") != self.server.host
            or self.headers.get("Origin") != self.server.origin
            or self.headers.get("Transfer-Encoding")
            or self.headers.get_content_type() != "application/json"
            or not hmac.compare_digest(
                self.headers.get("X-Family-Session", "").encode(), self.server.access.encode()
            )
        ):
            return self.respond(403)
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= 48000:
                return self.respond(413)
            msg = json.loads(self.rfile.read(n))
        except (TypeError, ValueError, RecursionError):
            return self.respond(400)
        output = self.server.app.dispatch(msg)
        return self.respond(
            200, json.dumps(output, ensure_ascii=False).encode(), "application/json"
        )


class LocalServer(ThreadingHTTPServer):
    allow_reuse_address = False
    request_queue_size = 20

    def __init__(self, app):
        super().__init__(("127.0.0.1", 0), UI)
        self.host = "127.0.0.1:" + str(self.server_port)
        self.origin = "http://" + self.host
        self.access = secrets.token_urlsafe(32)
        self.app = app

    def handle_error(self, *args):
        # Never put requests, provider responses or local filesystem paths in a log.
        pass


def create_app(demo=False):
    store = Store(None if demo else default_data_path() / "Standalone", demo=demo)
    if demo:
        for name, model, note in [
            ("家人甲", "demo-light", "我喜欢简短回答。"),
            ("家人乙", "demo-plus", "我想练习英语对话。"),
        ]:
            store.save(
                "",
                0,
                dict(
                    name=name,
                    provider="local",
                    base="http://127.0.0.1:11434/v1",
                    model=model,
                    effort="auto",
                    memory=note,
                    memoryOK=True,
                ),
            )
    app = FamilyService(store)
    if demo:
        # Fictional prices and usage make the warning state easy to try without any network.
        person = store.people()[0]["id"]
        row = app.execute(dict(action="budget", id=person))
        policy = dict(
            currency="CNY",
            limit="30",
            percent=80,
            primary=dict(mode="manual", input="2", output="8", cached="0.04"),
            backup=dict(
                connection=dict(provider="same", model="demo-plus", effort="low"),
                rate={"mode": "free"},
            ),
            consent=True,
            early=True,
        )
        row = app.execute(
            dict(
                action="saveBudget",
                id=person,
                identity=row["identity"],
                revision=row["revision"],
                policy=policy,
            )
        )
        app.execute(
            dict(
                action="reconcile",
                id=person,
                identity=row["identity"],
                revision=row["revision"],
                stamp=row["stamp"],
                month=row["month"],
                confirm=True,
                amount="24.60",
            )
        )
    return app


def main():
    parser = argparse.ArgumentParser(description="家庭微信 AI 助手 · 在本机管理家庭成员")
    parser.add_argument("--demo", action="store_true", help="虚构成员，内存存储，不连接微信或模型")
    parser.add_argument(
        "--tray", action="store_true", help="Windows 托盘模式，关闭浏览器后仍可从托盘打开"
    )
    args = parser.parse_args()
    tray_mode = args.tray and os.name == "nt"
    if tray_mode:
        from . import tray

        if tray.existing(args.demo):
            return 0
    try:
        app = create_app(args.demo)
    except (Problem, VaultError) as exc:
        if tray_mode:
            tray.alert(str(exc))
        else:
            print(str(exc), file=sys.stderr)
        return 1
    try:
        with LocalServer(app) as server:
            if tray_mode:
                try:
                    tray.run(server, args.demo)
                except Problem as exc:
                    tray.alert(str(exc))
                    return 1
                return 0
            app.begin()
            link = server.origin + "/#" + server.access
            print("演示模式 · 数据退出即清空" if args.demo else "家庭微信 AI 助手 · 已在本机启动")
            print("浏览器关闭后仍在运行。请保留本窗口，按 Ctrl+C 停止。")
            if not webbrowser.open(link):
                print("请仅在本机打开此临时管理链接，勿转发。")
                print(link)
            print("需要重新打开管理页时，在这里按回车。")

            def reopen():
                while not app.closed.is_set():
                    try:
                        if not sys.stdin.readline():
                            return
                        webbrowser.open(link)
                    except (EOFError, OSError, AttributeError):
                        return

            threading.Thread(target=reopen, daemon=True).start()
            server.serve_forever(0.35)
    except KeyboardInterrupt:
        pass
    finally:
        app.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
