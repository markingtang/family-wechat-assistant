"""Billing tests use only synthetic data and in-process or loopback services."""

from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Barrier, Thread
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock
from family_ai.budget import BudgetBook, HOST
from family_ai.pricing import (
    Rate,
    units,
    money,
    decimal_field,
    estimate_size,
    audio_fee,
    resolve_rate,
)
from family_ai.providers import Failure, ModelClient, Usage, error_code, Problem, adapted_request
from family_ai.service import FamilyService
from family_ai.store import Store
from test_family import NOW, Wire, config, binding, raw

RATE = {"mode": "manual", "input": "10", "output": "20"}
COUNTS = {"input_tokens": 100, "output_tokens": 50, "total_tokens": 150}
FREE = {"mode": "free"}


def options(**kw):
    return dict(dict(currency="USD", limit="1", percent=80, primary=RATE), **kw)


def second(**kw):
    return dict(
        dict(connection={"provider": "same", "model": "alternative", "effort": "high"}, rate=RATE),
        **kw,
    )


class Costs(unittest.TestCase):
    def test_precise_amounts_and_rejections(self):
        self.assertEqual(money(1), "0.000000000001")
        self.assertEqual(money(units("100")), "100")
        self.assertEqual(decimal_field("0000.50"), "0.5")
        for item in ("-1", "0", "1.111", "1e+1", " 2", "0.001", "NaN", "", True, {}, 0.5, "３"):
            with self.subTest(value=item), self.assertRaises(Problem):
                decimal_field(item)

    def test_price_splits(self):
        cached = Rate(10_000_000, 20_000_000, 1_000_000, 12_000_000)
        self.assertEqual(
            money(
                cached.fee(
                    dict(
                        COUNTS, input_tokens_details={"cached_tokens": 40, "cache_write_tokens": 20}
                    )
                )
            ),
            "0.00168",
        )
        self.assertEqual(
            money(
                cached.fee(
                    {"prompt_tokens": 100, "completion_tokens": 50, "prompt_cache_hit_tokens": 50}
                )
            ),
            "0.00155",
        )
        self.assertEqual(
            money(
                audio_fee(
                    {
                        "input_token_details": {"audio_tokens": 100, "text_tokens": 4},
                        "output_tokens": 10,
                    },
                    "USD",
                )
            ),
            "0.000355",
        )
        for u in (
            {},
            None,
            {"total_tokens": 150},
            dict(COUNTS, input_tokens=-3),
            dict(COUNTS, input_tokens=False),
            dict(COUNTS, total_tokens=0),
            dict(COUNTS, input_tokens_details={"cached_tokens": 101}),
        ):
            self.assertIsNone(cached.fee(u))

    def test_official_rate_is_bound_to_service_and_currency(self):
        cfg = dict(provider="openai", model="gpt-6.3-astra")
        rate = resolve_rate(cfg, {"mode": "auto"}, "USD")
        self.assertEqual(money(rate.fee(COUNTS)), "0.0028")
        self.assertEqual(money(rate.fee(dict(input_tokens=300000, output_tokens=0))), "4.8")
        self.assertIsNone(resolve_rate(cfg, {"mode": "auto"}, "CNY"))
        self.assertIsNone(resolve_rate(dict(cfg, provider="compatible"), {"mode": "auto"}, "USD"))
        self.assertIsNone(resolve_rate(cfg, FREE, "USD"))

    def test_codes_are_exact(self):
        for code in (
            "credit_balance_exhausted",
            "insufficient_quota",
            "api_key_spend_limit_exceeded",
            "organization_usage_limit_exceeded",
            "billing_hard_limit_reached",
        ):
            self.assertEqual(error_code(429, {"error": {"code": code}}), "quota")
        self.assertEqual(error_code(402, {}), "quota")
        self.assertEqual(error_code(401, {"error": {"code": "insufficient_quota"}}), "auth")
        self.assertEqual(error_code(429, {"error": {"message": "insufficient_quota"}}), "rate")
        self.assertEqual(error_code(500, {}), "offline")

    def test_image_weight_and_adaptation(self):
        req = {
            "input": [
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": "abc"},
                        {"type": "input_image", "image_url": "data:image/jpeg;base64,DEMO"},
                    ],
                }
            ],
            "instructions": "style",
            "max_output_tokens": 128,
        }
        method, body = adapted_request(config("A"), req)
        self.assertEqual(method, "chat/completions")
        self.assertEqual(body["messages"][0]["content"], "style")
        self.assertGreater(estimate_size(req), 8192)
        self.assertEqual(
            estimate_size(req),
            estimate_size(json.loads(json.dumps(req).replace("DEMO", "a" * 180000))),
        )
        method, body = adapted_request(config("A", provider="openai", model="custom"), req)
        self.assertEqual(method, "responses")
        self.assertEqual(body["input"], req["input"])
        self.assertFalse(body["store"])


class Members(unittest.TestCase):
    def setUp(self):
        self.now = NOW
        self.s = Store(demo=True, clock=lambda: self.now)
        self.wire = Wire()
        self.client = Mock()
        self.client.generate.return_value = ("answer", Usage(COUNTS))
        self.app = FamilyService(self.s, wx=self.wire, model=self.client)
        self.b = self.app.budgets
        self.a, self.x = self.add("one")
        self.other, self.y = self.add("two")

    def tearDown(self):
        self.app.close()

    def add(self, name):
        person = self.s.save("", 0, config(name, memory="note " + name, model="first"))
        self.s.bind(person, 1, binding(name))
        self.s.manage(person, 2, "start")
        return person, self.s.active()[-1][1]

    def read(self, p=None):
        return self.app.execute({"action": "budget", "id": p or self.a})

    def change(self, op="saveBudget", p=None, **values):
        row = self.read(p)
        req = {k: row[k] for k in ("revision", "stamp", "identity", "month")}
        return self.app.execute(
            dict({"action": op, "id": p or self.a, "confirm": True, **req}, **values)
        )

    def set_policy(self, p=None, **kwargs):
        return self.change(p=p, policy=options(**kwargs))

    def talk(self, number, text="hello", other=False):
        p, g, n = (self.other, self.y, "two") if other else (self.a, self.x, "one")
        self.wire.rows = {"bot-" + n: [raw(n, text, number, create_time_ms=(self.now + 2) * 1000)]}
        self.app.cycle(p, g)

    def test_unchanged_defaults_and_unlimited_does_not_choke(self):
        self.assertEqual(self.read()["limit"], "")
        self.talk(1)
        self.assertEqual(self.read()["unknown"], 1)
        self.assertNotIn("_limit", self.client.generate.call_args.args[0])
        with self.assertRaises(Problem):
            self.set_policy(currency="CNY")
        self.change("reconcile", amount="0.1234")
        self.set_policy(currency="CNY", limit="", notify="0.12")
        self.talk(2)
        self.assertEqual(self.read()["spent"], "0.1254")
        self.assertTrue(self.read()["warning"])
        self.assertEqual(self.read(self.other)["spent"], "0")

    def test_monthly_threshold_and_member_isolation(self):
        self.set_policy(limit="0.1", percent=80)
        self.change("reconcile", amount="0.079")
        self.assertFalse(self.read()["warning"])
        self.talk(1)
        self.assertTrue(self.read()["warning"])
        self.assertEqual(self.read()["remaining"], "0.019")
        self.change("reconcile", amount="0.10")
        self.talk(2)
        self.assertEqual(self.read()["reason"], "cap")
        self.assertEqual(len(self.wire.sent), 1)
        self.talk(3, other=True)
        self.assertEqual(self.wire.sent[-1][0], "peer-two")
        self.talk(4, "查看记忆")
        self.assertEqual(self.wire.sent[-1][-1], "note one")
        self.assertEqual(self.client.generate.call_count, 2)
        self.assertTrue(self.s.current(self.a, self.x))
        self.assertEqual(self.read(self.other)["limit"], "")

    def test_month_rollover_does_not_reset_memory(self):
        self.set_policy()
        self.change("reconcile", amount="1")
        self.talk(1)
        self.assertFalse(self.client.generate.called)
        old = self.read()["month"]
        self.now += 32 * 86400
        self.assertNotEqual(old, self.read()["month"])
        self.talk(2)
        self.assertEqual(self.read()["spent"], "0.002")
        self.assertEqual(self.s.detail(self.a)["memory"], "note one")

    def test_single_retry_and_context_survive(self):
        self.set_policy(consent=True, backup=second())
        self.talk(1, "question one")
        self.client.generate.side_effect = [
            Failure("quota"),
            ("second answer", Usage(COUNTS)),
            ("third answer", Usage(COUNTS)),
        ]
        self.talk(2, "follow up")
        self.talk(3, "continue")
        calls = self.client.generate.call_args_list
        self.assertEqual(
            [c.args[0]["model"] for c in calls], ["first", "first", "alternative", "alternative"]
        )
        self.assertEqual(calls[1].args[1:], calls[2].args[1:])
        self.assertEqual(calls[2].args[0]["memory"], "note one")
        self.assertEqual(calls[2].args[2], [["question one", "answer"]])
        self.assertEqual(calls[3].args[2][-1], ["follow up", "second answer"])
        self.assertEqual(len(self.wire.sent), 3)
        self.assertEqual(self.s.detail(self.a)["model"], "first")
        self.assertEqual(self.read()["backupCost"], "0.004")
        self.assertEqual(self.read()["spent"], "0.006")
        self.assertTrue(self.read()["exhausted"])
        self.change("resetRoute")
        self.assertFalse(self.read()["exhausted"])
        self.assertEqual(self.read()["spent"], "0.006")
        self.assertEqual(self.s.detail(self.a)["recent"], 3)

    def test_free_local_only_at_cap(self):
        self.set_policy(backup=second(rate=FREE), consent=True)
        self.change("reconcile", amount="1")
        self.talk(1)
        self.assertEqual(self.client.generate.call_args.args[0]["model"], "alternative")
        self.assertTrue(self.read()["active"])
        self.assertEqual(self.read()["spent"], "1")
        self.set_policy(consent=True, backup=second())
        self.talk(2)
        self.assertEqual(self.client.generate.call_count, 1)
        self.assertTrue(self.read()["capped"])

    def test_affordability_selects_cheaper_when_headroom_too_small(self):
        self.set_policy(
            limit="0.01",
            primary={"mode": "manual", "input": "1000", "output": "100"},
            backup=second(rate={"mode": "manual", "input": "1", "output": "1"}),
            consent=True,
        )
        self.talk(1)
        self.assertEqual(self.client.generate.call_args.args[0]["model"], "alternative")
        self.assertEqual(self.read()["reason"], "budget")
        self.assertEqual(self.read()["spent"], "0.00015")

    def test_switch_early_and_return_next_month(self):
        self.set_policy(early=True, backup=second(rate=FREE), consent=True)
        self.change("reconcile", amount="0.8")
        self.talk(1)
        self.assertEqual(self.read()["reason"], "threshold")
        self.assertTrue(self.read()["warning"])
        self.assertEqual(self.read()["spent"], "0.8")
        self.now += 32 * 86400
        self.talk(2)
        self.assertEqual(self.client.generate.call_args.args[0]["model"], "first")
        self.assertFalse(self.read()["active"])

    def test_uncertain_network_does_not_retry_or_release(self):
        self.set_policy(consent=True, backup=second(), busy=True)
        self.client.generate.side_effect = Failure("offline")
        self.talk(1)
        self.assertEqual(self.client.generate.call_count, 1)
        self.assertGreater(units(self.read()["reserved"]), 0)
        self.assertEqual(self.read()["unknown"], 1)
        self.change("reconcile", amount="0.22")
        self.assertEqual(self.read()["reserved"], "0")
        self.assertEqual(self.read()["remaining"], "0.78")

    def test_rate_limit_requires_opt_in_and_reverts(self):
        self.set_policy(consent=True, backup=second(), busy=True)
        self.client.generate.side_effect = [
            Failure("rate"),
            ("answer", Usage(COUNTS)),
            ("answer", Usage(COUNTS)),
        ]
        self.talk(1)
        self.talk(2)
        self.assertEqual(
            [row.args[0]["model"] for row in self.client.generate.call_args_list],
            ["first", "alternative", "first"],
        )

    def test_both_exhausted_single_hop(self):
        self.set_policy(backup=second(), consent=True)
        self.client.generate.side_effect = Failure("quota")
        self.talk(1)
        self.assertEqual(self.client.generate.call_count, 2)
        self.assertFalse(self.wire.sent)
        self.assertEqual(self.read()["reason"], "backupQuota")
        self.assertTrue(self.s.current(self.other, self.y))

    def test_usage_even_when_delivery_or_format_fails(self):
        self.set_policy()
        self.wire.result = "uncertain"
        self.talk(1)
        self.talk(1)
        self.client.generate.side_effect = Failure("format", COUNTS)
        self.talk(2)
        self.assertEqual(self.read()["spent"], "0.004")
        self.assertEqual(self.s.detail(self.a)["recent"], 0)
        self.assertEqual(len(self.wire.sent), 1)

    def test_no_unapproved_recipient_or_fallback(self):
        with self.assertRaises(Problem):
            self.set_policy(backup=second())
        with self.assertRaises(Problem):
            self.set_policy(
                backup=second(connection={"provider": "same", "model": "first"}), consent=True
            )
        with self.assertRaises(Problem):
            self.set_policy(primary={"mode": "auto"})
        with self.assertRaises(Problem):
            self.app.execute(dict(action="budget", id=HOST))
        self.assertFalse(self.read()["policy"]["backup"])

    def test_stop_mid_generation_aborts_failover(self):
        self.set_policy(backup=second(), consent=True)

        def stop(*args):
            self.s.manage(self.a, 3, "pause")
            raise Failure("quota")

        self.client.generate.side_effect = stop
        self.talk(1)
        self.assertEqual(self.client.generate.call_count, 1)
        self.assertFalse(self.wire.sent)

    def test_adjustment_invalidates_stale_forms(self):
        o = self.set_policy()
        self.talk(1)
        with self.assertRaises(Problem):
            self.change("reconcile", amount="0", stamp=o["stamp"])
        self.assertEqual(self.read()["spent"], "0.002")
        with self.assertRaises(Problem):
            self.set_policy(currency="CNY")

    def test_no_destructive_save_when_usage_changes(self):
        self.set_policy()

        def edit(*args):
            with self.assertRaises(Problem):
                self.set_policy(limit="0.23")
            return ("ok", Usage(COUNTS))

        self.client.generate.side_effect = edit
        self.talk(1)
        self.assertEqual(self.read()["limit"], "1")

    def test_delete_erases_billing_only_for_owner(self):
        self.set_policy()
        self.set_policy(self.other, limit="2")
        self.s.manage(self.a, 3, "pause")
        self.s.manage(self.a, 4, "delete")
        self.assertEqual(self.s.db.execute("SELECT count(*) FROM budgets").fetchone()[0], 1)
        self.assertEqual(self.read(self.other)["limit"], "2")

    def test_simultaneous_members_have_independent_reservations(self):
        self.set_policy()
        self.set_policy(self.other, primary=dict(RATE, input="5", output="10"))
        both = Barrier(2, timeout=8)

        def run(person):
            cfg = self.s.config(person, None)

            def generate(current):
                self.assertEqual(current["memory"], cfg["memory"])
                both.wait()
                self.assertTrue(self.read()["pending"])
                self.assertTrue(self.read(self.other)["pending"])
                with self.assertRaises(Failure) as err:
                    self.b.answer(person, cfg, 100, generate, lambda: True)
                self.assertEqual(err.exception.code, "busy_budget")
                both.wait()
                return "ok", Usage(COUNTS)

            return self.b.answer(person, cfg, 100, generate, lambda: True)

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(run, [self.a, self.other])), [("ok", 150), ("ok", 150)])
        self.assertEqual(self.read()["spent"], "0.002")
        self.assertEqual(self.read(self.other)["spent"], "0.001")
        self.assertEqual(self.read(self.other)["reserved"], "0")

    def test_midnight_settlement_and_rollover(self):
        self.now = datetime(2026, 12, 31, 23, 59, 59).timestamp()
        self.set_policy()

        def generate(current):
            self.now += 2
            self.assertEqual(self.read()["month"], "2026-12")
            return "ok", Usage(COUNTS)

        cfg = self.s.config(self.a, None)
        self.b.answer(self.a, cfg, 100, generate, lambda: True)
        self.assertEqual(self.read()["month"], "2027-01")
        self.assertEqual(self.read()["remaining"], "1")
        self.b.answer(self.a, cfg, 100, lambda c: ("ok", Usage(COUNTS)), lambda: True)
        self.assertEqual(self.read()["spent"], "0.002")
        with self.s.lock:
            d = self.b._read(self.s.db, self.a, cfg)
            self.assertEqual(d["previous"]["spent"], units("0.002"))

    def test_rate_is_transient_and_auth_does_not_forward(self):
        self.set_policy(consent=True, backup=second())
        self.client.generate.side_effect = [Failure("rate"), ("ok", Usage(COUNTS)), Failure("auth")]
        self.talk(1)
        self.assertTrue(self.s.current(self.a, self.x))
        self.talk(2)
        self.talk(3)
        self.assertEqual(
            [c.args[0]["model"] for c in self.client.generate.call_args_list], ["first"] * 3
        )
        self.assertEqual(self.read()["spent"], "0.002")
        self.assertFalse(self.s.current(self.a, self.x))
        self.assertEqual(len(self.wire.sent), 1)
        self.assertEqual(error_code(401, {"error": {"code": "rate_limit_exceeded"}}), "auth")

    def test_partial_usage_never_causes_an_extra_attempt(self):
        self.set_policy(consent=True, backup=second())
        self.client.generate.side_effect = Failure("quota", COUNTS)
        self.talk(1)
        self.assertEqual(self.client.generate.call_count, 1)
        self.assertEqual(self.read()["spent"], "0.002")
        self.assertFalse(self.wire.sent)

    def test_pending_and_unpriced_are_distinct(self):
        self.set_policy()
        self.client.generate.side_effect = Failure("offline")
        self.talk(1)
        self.set_policy(limit="")
        self.talk(2)
        self.assertGreater(units(self.read()["reserved"]), 0)
        self.assertEqual(self.read()["unknown"], 2)
        with self.assertRaises(Problem):
            self.set_policy()
        self.change("reconcile", amount="0")
        self.set_policy()

    def test_early_switch_never_forwards_unapproved_photos(self):
        self.set_policy(consent=True, early=True, backup=second())
        self.change("reconcile", amount="0.8")
        cfg = self.s.config(self.a, None)
        callback = Mock(return_value=("ok", Usage(COUNTS)))
        self.b.answer(self.a, cfg, 200, callback, lambda: True, photo=True)
        self.assertEqual(callback.call_args.args[0]["model"], "first")
        callback.side_effect = Failure("quota")
        with self.assertRaises(Failure):
            self.b.answer(self.a, cfg, 100, callback, lambda: True, photo=True)
        self.assertEqual(callback.call_count, 2)
        self.assertEqual(self.read()["reason"], "photo")

    def test_disable_alert_suppresses_tray_but_keeps_cap(self):
        self.set_policy(warn=False)
        self.change("reconcile", amount="1")
        self.s.demo = False
        try:
            self.assertTrue(self.read()["capped"])
            self.assertEqual(self.app.fee_alerts(), (0, False))
            self.set_policy(warn=True)
            self.assertEqual(self.app.fee_alerts(), (1, True))
            self.assertEqual(self.app.fee_alerts(), (1, False))
        finally:
            self.s.demo = True


class OfflineEndpoint(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.append((self.headers["Authorization"], payload))
        if self.server.exhausted:
            status = 429
            response = {"error": {"code": "insufficient_quota"}}
        else:
            status = 200
            response = {"choices": [{"message": {"content": "ok"}}], "usage": COUNTS}
        data = json.dumps(response).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@unittest.skipUnless(os.name == "nt", "Windows user protection")
class WindowsLedger(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name).resolve()
        self.file = self.path / "family.sqlite3"
        self.cfg = config(
            "one", memory="synthetic-note-one", secret="offline-only-primary", model="primary"
        )
        self.back = dict(
            provider="local",
            base="http://127.0.0.1:8888/v1",
            model="second",
            secret="offline-only-secondary",
            effort="medium",
        )

    def open(self):
        store = Store(self.path, clock=lambda: NOW)
        app = FamilyService(store, wx=Wire())
        self.addCleanup(app.close)
        return store, app.budgets, app

    def setup_policy(self, book, owner, cfg):
        state = book.get(owner, cfg, detail=True)
        return book.change(
            owner,
            cfg,
            dict(
                action="saveBudget",
                revision=state["revision"],
                identity=state["identity"],
                policy=options(backup=second(connection=self.back), consent=True),
            ),
        )

    def test_migrate_reopen_interrupted_and_protect_keys(self):
        s = Store(self.path, clock=lambda: NOW)
        try:
            owner = s.save("", 0, self.cfg)
        finally:
            s.close()
        # Rebuild the previous release's schema using only our own fixture.
        db = sqlite3.connect(self.file)
        try:
            db.execute("DROP TABLE budgets")
            db.commit()
        finally:
            db.close()
        s = Store(self.path, clock=lambda: NOW)
        try:
            b = BudgetBook(s)
            cfg = s.config(owner, None)
            self.assertEqual(cfg["memory"], "synthetic-note-one")
            self.assertEqual(b.get(owner, cfg)["limit"], "")
            view = self.setup_policy(b, owner, cfg)
            self.assertNotIn("offline-only", json.dumps(view))
            self.assertTrue(view["policy"]["backup"]["connection"]["hasKey"])
            b._reserve(owner, cfg, 500, 2048, False, "", None, lambda: True)
            self.assertTrue(b.get(owner, cfg)["pending"])
        finally:
            s.close()
        blob = self.file.read_bytes()
        for marker in (b"offline-only", b"synthetic-note-one", b"127.0.0.1", b'"pending"'):
            self.assertNotIn(marker, blob)
        s, b, app = self.open()
        cfg = s.config(owner, None)
        row = b.get(owner, cfg, detail=True)
        self.assertEqual(row["unknown"], 1)
        self.assertFalse(row["pending"])
        self.assertEqual(row["reserved"], "0.04596")
        self.assertEqual(b.old_backup(owner, cfg, 1)["secret"], self.back["secret"])
        self.assertNotIn("offline-only", json.dumps(app.list_people()))
        result = b.change(
            owner,
            cfg,
            dict(
                action="reconcile",
                confirm=True,
                amount="0.3",
                revision=row["revision"],
                identity=row["identity"],
                stamp=row["stamp"],
                month=row["month"],
            ),
        )
        self.assertEqual(result["remaining"], "0.7")
        self.assertEqual(result["unknown"], 0)
        self.back.update(provider="compatible", base="https://api.example.org/v1", secret="")
        with self.assertRaises(Problem):
            self.setup_policy(b, owner, cfg)

    def endpoint(self, exhausted):
        server = ThreadingHTTPServer(("127.0.0.1", 0), OfflineEndpoint)
        server.calls = []
        server.exhausted = exhausted
        thread = Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server, f"http://127.0.0.1:{server.server_port}/v1"

    def test_two_loopback_providers_one_answer(self):
        main, self.cfg["base"] = self.endpoint(True)
        alt, self.back["base"] = self.endpoint(False)
        s, b, app = self.open()
        owner = s.save("", 0, self.cfg)
        cfg = s.config(owner, None)
        self.setup_policy(b, owner, cfg)
        s.bind(owner, 1, binding("one"))
        s.manage(owner, 2, "start")
        app.wx.rows = {"bot-one": [raw("one")]}
        app.cycle(*s.active()[0])
        self.assertIsInstance(app.model, ModelClient)
        self.assertEqual(len(app.wx.sent), 1)
        self.assertEqual(len(main.calls), 1)
        self.assertEqual(len(alt.calls), 1)
        key, body = main.calls[0]
        key2, body2 = alt.calls[0]
        self.assertEqual(key, "Bearer " + self.cfg["secret"])
        self.assertEqual(key2, "Bearer " + self.back["secret"])
        self.assertEqual(body["messages"], body2["messages"])
        self.assertIn("synthetic-note-one", body2["messages"][0]["content"])
        self.assertEqual(body2["reasoning_effort"], "medium")
        self.assertLessEqual(body2["max_tokens"], 2048)
        self.assertEqual(b.get(owner, cfg)["spent"], "0.002")
        self.assertEqual(s.detail(owner)["recent"], 1)
