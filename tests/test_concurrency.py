"""End-to-end dispatch, with no personal accounts, service charges, or external traffic."""

import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from family_ai.providers import Failure, request_json, profile, make_body
from family_ai.service import FamilyService
from family_ai.store import Store
from test_family import NOW, raw, config, binding, Wire


class FakeService(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        n = int(self.headers["Content-Length"])
        data = json.loads(self.rfile.read(n))
        self.server.seen.append((self.path, data, self.headers["Authorization"]))
        if data["model"] == "demo-slow":
            self.server.entered.set()
            self.server.release.wait(8)
        body = json.dumps(
            {"choices": [{"message": {"content": data["model"]}}], "usage": {"total_tokens": 25}}
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.send_response(302)
        self.send_header("Location", "/rejected")
        self.server.hits += 1
        self.end_headers()


class WorkerTests(unittest.TestCase):
    def setUp(self):
        f = self.host = ThreadingHTTPServer(("127.0.0.1", 0), FakeService)
        f.hits = 0
        f.seen = []
        f.entered = threading.Event()
        f.release = threading.Event()
        self.base = f"http://127.0.0.1:{f.server_port}"
        self.t = threading.Thread(target=f.serve_forever, daemon=True)
        self.t.start()

    def tearDown(self):
        self.host.release.set()
        self.host.shutdown()
        self.host.server_close()

    def test_redirects_are_not_followed(self):
        with self.assertRaises(Failure):
            request_json(self.base + "/v1/models", {"Authorization": "Bearer test-only"})
        self.assertEqual(self.host.hits, 1)

    @unittest.skipUnless(os.name == "nt", "Windows protection")
    def test_two_live_workers_with_separate_apis_and_pause(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp).resolve(), clock=lambda: NOW)
            refs = []
            wx = Wire()
            for name in ["slow", "fast"]:
                p = store.save(
                    "",
                    0,
                    config(
                        name,
                        base=self.base + "/" + name + "/v1",
                        secret="input-" + name,
                        model="demo-" + name,
                        effort="high" if name == "slow" else "low",
                        memory="note-" + name,
                    ),
                )
                store.bind(p, 1, binding(name))
                store.manage(p, 2, "start")
                refs.append(p)
                wx.rows["bot-" + name] = [raw(name)]
            app = FamilyService(store, wx=wx)
            try:
                app.begin()
                self.assertTrue(self.host.entered.wait(4))
                end = time.monotonic() + 4
                while time.monotonic() < end and not wx.sent:
                    time.sleep(0.025)
                self.assertEqual([x[0] for x in wx.sent], ["peer-fast"])
                store.manage(refs[0], 3, "pause")
                self.host.release.set()
                time.sleep(0.5)
                self.assertEqual(len(self.host.seen), 2)
                self.assertEqual(len(wx.sent), 1)
                self.assertEqual(store.detail(refs[1])["accepted"], 1)
                self.assertFalse(store.detail(refs[0])["enabled"])
                for route, body, key in self.host.seen:
                    label = route.split("/")[1]
                    self.assertEqual("Bearer input-" + label, key)
                    self.assertEqual("demo-" + label, body["model"])
                    self.assertEqual("high" if label == "slow" else "low", body["reasoning_effort"])
                    self.assertIn("note-" + label, str(body))
                    self.assertNotIn("note-" + ("fast" if label == "slow" else "slow"), str(body))
            finally:
                self.host.release.set()
                threads = list(app.workers.values())
                app.close()
                for worker in threads:
                    worker.join(5)
                self.assertFalse(app.workers)

    def test_kimi_thinking_modes(self):
        for name, choice in [("kimi-k3", "max"), ("kimi-k2.5", "none")]:
            cfg = profile(config("A", model=name, effort=choice, provider="kimi"), {})
            _, body = make_body(cfg, "abc", [])
            if name == "kimi-k3":
                self.assertEqual(body["reasoning_effort"], "max")
                self.assertNotIn("thinking", body)
            else:
                self.assertEqual(body["thinking"]["type"], "disabled")
