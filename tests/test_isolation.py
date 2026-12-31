"""Transport, separation, consent, and recovery. The only sockets used are loopback."""

import os
import json
import tempfile
from pathlib import Path
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

from family_ai.__main__ import LocalServer, create_app
from family_ai.providers import Failure, ModelClient, Problem, endpoint, make_body, profile
from family_ai.service import FamilyService
from family_ai.store import Store
from family_ai.wechat import WeChat, incoming, split_text, trusted_base, HOME
from family_ai.photos import origin
from family_ai.vault import WindowsVault, VaultError
from test_family import NOW, Wire, FakeModel, binding, config, raw


class Providers(unittest.TestCase):
    def test_switch_does_not_forward_secret(self):
        old = profile(config("A", provider="openai", secret="synthetic"), {})
        self.assertEqual(profile(config("A", provider="openai"), old)["secret"], "synthetic")
        for name, base in [
            ("deepseek", ""),
            ("compatible", "https://example.invalid/v1"),
            ("compatible", old["base"]),
            ("local", "http://127.0.0.1:18080/v1"),
        ]:
            cfg = profile(config("A", provider=name, base=base), old)
            self.assertFalse(cfg["secret"])
        self.assertFalse(profile(config("A", provider="openai", forgetKey=True), old)["secret"])

    def test_address_allowlist(self):
        self.assertEqual(endpoint("local", "http://[::1]:8080/v1/"), "http://[::1]:8080/v1")
        for kind, url in [
            ("local", "http://localhost.example.invalid/v1"),
            ("local", "http://192.168.100.1"),
            ("local", "http://127.0.0.1@foo.example"),
            ("compatible", "http://bad.invalid/"),
            ("responses", "https://api.example.invalid/v1?private"),
            ("compatible", "https://example.invalid:99999/"),
            ("compatible", "https://x:y@example.invalid"),
            ("compatible", "https://example.invalid/v1#token"),
            ("local", "file:///tmp/abc"),
        ]:
            with self.subTest(kind=kind, url=url), self.assertRaises(Problem):
                endpoint(kind, url)

    def test_no_sponsor_leak(self):
        with self.assertRaises(Problem):
            profile(config("One", provider="sponsor"), {})
        cfg = profile(config("A", provider="sponsor", base="https://other.invalid"), {}, True)
        self.assertEqual(cfg["base"], "https://api.openai.com/v1")
        cfg["base"] = "https://other.invalid/v1"
        with self.assertRaises(Failure):
            ModelClient(lambda: self.fail("should not read key")).models(cfg)

    def test_memory_consent(self):
        with self.assertRaises(Problem):
            profile(config("A", memory="a", memoryOK=False), {})

    def test_models_and_effort_payloads(self):
        for kind, effort in [
            ("openai", "low"),
            ("responses", "high"),
            ("compatible", "medium"),
            ("deepseek", "high"),
            ("deepseek", "none"),
            ("local", "auto"),
            ("kimi", "auto"),
        ]:
            base = "http://127.0.0.1:8844/v1" if kind == "local" else "https://service.example/v1"
            cfg = profile(
                config("one", provider=kind, effort=effort, base=base, memory="input-one"), {}
            )
            path, body = make_body(cfg, "now", [("earlier", "reply")])
            self.assertIn("input-one", str(body))
            self.assertIn("earlier", str(body))
            if path == "responses":
                self.assertEqual(body["reasoning"], dict(effort=effort))
                self.assertFalse(body["store"])
            elif effort == "auto":
                self.assertNotIn("reasoning_effort", body)
                self.assertNotIn("thinking", body)
            elif kind == "deepseek" and effort == "none":
                self.assertEqual(body["thinking"]["type"], "disabled")
            else:
                self.assertEqual(body["reasoning_effort"], effort)
        with self.assertRaises(Problem):
            profile(config("one", provider="deepseek", effort="medium"), {})

    def test_chat_and_response_clients(self):
        seen = []

        def http(url, headers, obj, timeout):
            seen.append((url, headers["Authorization"], obj))
            if url.endswith("/models"):
                return dict(data=[dict(id="demo"), dict(id="invalid id"), dict(id="demo")])
            if url.endswith("/responses"):
                return dict(
                    status="completed",
                    output=[
                        dict(type="reasoning", content=[dict(text="private thought")]),
                        dict(type="message", content=[dict(type="output_text", text="one")]),
                    ],
                    usage=dict(total_tokens=3),
                )
            return dict(choices=[dict(message=dict(content="two"))], usage=dict(total_tokens=5))

        model = ModelClient(http=http)
        one = profile(config("one", provider="openai", secret="test-a"), {})
        two = profile(config("two", provider="deepseek", secret="test-b"), {})
        self.assertEqual(model.models(one), ["demo"])
        self.assertEqual(model.generate(one, "Q"), ("one", 3))
        self.assertEqual(model.generate(two, "Q"), ("two", 5))
        self.assertEqual([x[1] for x in seen], ["Bearer test-a", "Bearer test-a", "Bearer test-b"])
        self.assertFalse(any("Bearer" in str(x[2]) for x in seen))

    def test_emoji_and_spaces(self):
        sample = "x" * 1700 + "\n  缩进文本" + "🍊" * 1100 + "    "
        parts = split_text(sample)
        self.assertEqual("".join(parts), sample)
        self.assertTrue(all(len(p) <= 1800 and len(p.encode()) <= 3500 for p in parts))

    def test_qr_and_cdn_do_not_allow_arbitrary_domains(self):
        for addr in (
            "http://ilinkai.weixin.qq.com",
            "https://ilinkai.weixin.qq.com.other.invalid",
            "https://ilinkai.weixin.qq.com@other.invalid",
            "https://ilinkai.weixin.qq.com/fake",
        ):
            with self.assertRaises(Failure):
                trusted_base(addr)
        with self.assertRaises(Failure):
            origin(dict(full_url="https://example.invalid/photo"))
        self.assertTrue(origin(dict(encrypt_query_param="abc+")).endswith("abc%2B"))

    def test_scan_missing_identity_rejected(self):
        def confirm(*args, **kw):
            return dict(status="confirmed", ilink_bot_id="bot", bot_token="fake")

        with self.assertRaises(Problem):
            WeChat(confirm).scan(HOME, "fake")

    def test_wire_names_and_target(self):
        calls = []

        def http(url, headers, body=None, timeout=30):
            calls.append((url, body))
            if "qrcode_status" in url:
                return dict(
                    status="confirmed",
                    ilink_bot_id="bot-A",
                    ilink_user_id="peer-A",
                    bot_token="test",
                )
            return dict(ret=0)

        wx = WeChat(http)
        status, b = wx.scan(HOME, "x")
        self.assertEqual(status, "confirmed")
        wx.poll(b, "CUR")
        self.assertEqual(wx.send(b, "only-here", "s", 0, "hello"), "accepted")
        self.assertEqual(calls[-2][1]["get_updates_buf"], "CUR")
        self.assertEqual(calls[-1][1]["msg"]["to_user_id"], "peer-A")
        self.assertIsNone(incoming(raw("other"), b, {}))


@unittest.skipUnless(os.name == "nt", "Windows DPAPI")
class Persistence(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name).resolve()
        self.t = NOW
        self.store = Store(self.path, clock=lambda: self.t)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_dpapi_binding(self):
        v = WindowsVault()
        blob = v.seal("one", dict(x="sample"))
        self.assertNotIn(b"sample", blob)
        self.assertEqual(v.open("one", blob)["x"], "sample")
        with self.assertRaises(VaultError):
            v.open("another", blob)

    def test_second_instance_is_rejected(self):
        with self.assertRaises(Problem):
            Store(self.path)

    def test_restart_and_no_plaintext_on_disk(self):
        s = self.store
        p = s.save(
            "",
            0,
            config("SimulatedOwner", secret="only-example-value", memory="something-unique-here"),
        )
        s.bind(p, 1, binding("SimulatedOwner"))
        s.manage(p, 2, "start")
        safe = json.dumps([s.people(), s.detail(p)])
        self.assertNotIn("test-binding", safe)
        self.assertNotIn("only-example-value", safe)
        self.assertNotIn("something-unique-here", json.dumps(s.people()))
        s.close()
        for f in self.path.iterdir():
            for secret in (
                b"SimulatedOwner",
                b"test-binding",
                b"only-example-value",
                b"something-unique-here",
            ):
                self.assertNotIn(secret, f.read_bytes())
        self.store = Store(self.path)
        self.assertEqual(self.store.detail(p)["memory"], "something-unique-here")
        self.assertEqual(self.store.config(p, 3)["secret"], "only-example-value")
        self.assertTrue(self.store.active())

    def test_transactional_inbox_survives_reopen(self):
        s = self.store
        p = s.save("", 0, config("A"))
        s.bind(p, 1, binding("A"))
        s.manage(p, 2, "start")
        _, gen = s.active()[0]
        event = incoming(raw("A"), binding("A"), {})
        self.assertEqual(s.ingest(p, gen, "cursor-a", [event]), 1)
        s.close()
        self.store = Store(self.path, clock=lambda: NOW + 10)
        self.assertEqual(self.store.runtime(p, gen)["cursor"], "cursor-a")
        self.assertEqual(self.store.ingest(p, gen, "cursor-b", [event]), 0)
        k, _, _ = self.store.take(p, gen)
        self.store.plan(p, gen, k, "Question", "text", ["text"], 3)
        self.store.close()
        self.store = Store(self.path, clock=lambda: NOW + 12)
        self.assertIsNone(self.store.take(p, gen))
        self.assertEqual(self.store.detail(p)["unknown"], 1)

    def test_distinct_keys_and_clearing_recent(self):
        a = self.store.save(
            "", 0, config("A", provider="openai", secret="sample-value", memory="persistent")
        )
        self.store.bind(a, 1, binding("A"))
        self.store.manage(a, 2, "start")
        _, g = self.store.active()[0]
        wire = Wire()
        wire.rows = {"bot-A": [raw("A")]}
        app = FamilyService(self.store, wx=wire, model=FakeModel())
        app.cycle(a, g)
        self.assertEqual(self.store.detail(a)["recent"], 1)
        self.store.save(a, 3, config("A", provider="deepseek", memory="persistent"))
        d = self.store.detail(a)
        self.assertFalse(d["enabled"] or d["hasKey"] or d["recent"])
        self.assertEqual(d["memory"], "persistent")


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(True)
        self.server = LocalServer(self.app)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.app.close()

    def post(self, token, origin):
        req = urllib.request.Request(
            self.server.origin + "/manage",
            data=b'{"action":"list"}',
            headers={
                "Origin": origin,
                "Content-Type": "application/json",
                "X-Family-Session": token,
            },
        )
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            req, timeout=3
        ) as output:
            return json.loads(output.read())

    def test_control_session(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertTrue(self.post(self.server.access, self.server.origin)["ok"])
        for token, supplied_origin in [
            ("", self.server.origin),
            (self.server.access, "https://example.invalid"),
        ]:
            with self.assertRaises(urllib.error.HTTPError) as err:
                self.post(token, supplied_origin)
            self.assertEqual(err.exception.code, 403)

    def test_ui_cannot_send_raw_messages_or_get_secrets(self):
        for op in ["send", "token", "database", "readFile", "execute"]:
            self.assertFalse(self.app.dispatch({"action": op})["ok"])

    def test_preview_is_offline(self):
        with patch.object(self.app.model, "models", side_effect=AssertionError("network")):
            self.assertIn("demo-plus", self.app.execute(dict(action="models"))["models"])
