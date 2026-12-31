"""Synthetic primary, local model and clock. No live keys, accounts or network."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
import unittest
from unittest.mock import Mock, patch

from family_ai.budget import BudgetBook
from family_ai.providers import Failure, Problem, ModelClient, PRESETS, _retry_delay
from family_ai.recovery import Recovery
from family_ai.service import FamilyService
from family_ai.store import Store
from test_family import NOW, Wire, config, binding, raw

MODEL = "gpt-6.3-astra"
URL = PRESETS["openai"][1]
LOCAL = "http://127.0.0.1:11434/v1"
POLICY = dict(
    currency="USD",
    limit="",
    returnMinutes=30,
    consent=True,
    backup=dict(
        connection=dict(provider="local", base=LOCAL, model="offline", effort="none"),
        rate={"mode": "free"},
    ),
)
USAGE = {"input_tokens": 12, "output_tokens": 3, "total_tokens": 15}


def answer(text="OK", **changes):
    return dict(
        dict(
            object="response",
            model=MODEL,
            status="completed",
            usage=USAGE,
            output=[
                dict(
                    type="message",
                    role="assistant",
                    status="completed",
                    content=[dict(type="output_text", text=text)],
                )
            ],
        ),
        **changes,
    )


class Checks(unittest.TestCase):
    def setUp(self):
        self.now = NOW
        self.db = Store(demo=True, clock=lambda: self.now, sponsor=True)
        self.wire = Wire()
        self.http = Mock(side_effect=self.route)
        client = ModelClient(sponsor=lambda: "FAKE-KEY", http=self.http)
        self.app = FamilyService(self.db, wx=self.wire, model=client)
        self.book = self.app.budgets
        self.a = self.new_member("a")
        self.b = self.new_member("b")
        self.cfg = self.db.config(self.a, None)
        self.db.demo = False  # synthetic in-memory service; scheduled entry normally skips demo
        self.local = False
        self.failure = None
        self.result = answer()
        self.set_policy()

    def tearDown(self):
        self.app.close()

    def new_member(self, label):
        person = self.db.save(
            "",
            0,
            config(label, provider="sponsor", model=MODEL, effort="low", memory="private " + label),
        )
        self.db.bind(person, 1, binding(label))
        self.db.manage(person, 2, "start")
        return person

    def route(self, url, headers, body, **params):
        if url == LOCAL + "/chat/completions":
            self.assertEqual(headers, {})
            return {"choices": [{"message": {"content": "local"}}], "usage": USAGE}
        self.assertEqual(url, URL + "/responses")
        self.assertEqual(headers, {"Authorization": "Bearer FAKE-KEY"})
        if body.get("input") == "Reply only OK.":
            if self.failure:
                raise self.failure
            return self.result
        if self.local:
            raise Failure("quota")
        return answer("online")

    def status(self, p=None):
        return self.app.execute(dict(id=p or self.a, action="budget"))

    def change(self, op, p=None, **data):
        x = self.status(p)
        return self.app.execute(
            dict(
                id=p or self.a,
                action=op,
                identity=x["identity"],
                revision=x["revision"],
                confirm=True,
                stamp=x["stamp"],
                month=x["month"],
                **data,
            )
        )

    def set_policy(self, p=None, **kw):
        return self.change("saveBudget", p, policy=dict(POLICY, **kw))

    def say(self, i, text="secret question"):
        self.wire.rows = {"bot-a": [raw("a", text, i, create_time_ms=(self.now + 2) * 1000)]}
        self.app.cycle(self.a, dict(self.db.active())[self.a])

    def fallback(self):
        self.local = True
        self.say(1)
        self.assertTrue(self.status()["exhausted"])
        self.assertEqual(len(self.wire.sent), 1)

    def check(self, advance=1800):
        self.now += advance
        self.app.check_recovery()

    def test_happy_path_automatic_once_no_replay_no_private_content_or_credentials(self):
        self.check(7200)
        self.assertFalse(self.http.called)
        self.fallback()
        before = self.db.runtime(self.a, dict(self.db.active())[self.a])
        self.assertEqual(self.status()["recovery"]["next"], self.now + 1800)
        self.check(1799)
        self.assertEqual(self.http.call_count, 2)
        self.local = False
        self.check(1)
        state = self.status()
        self.assertFalse(state["active"])
        self.assertFalse(state["exhausted"])
        self.assertEqual(state["recovery"]["result"], "restored")
        self.assertEqual(state["recovery"]["next"], 0)
        self.assertEqual(state["recovery"]["checks"], 1)
        self.assertEqual(state["spent"], "0.000216")
        self.assertEqual(self.http.call_count, 3)
        self.assertEqual(
            self.http.call_args.args[2],
            dict(
                input="Reply only OK.",
                model=MODEL,
                reasoning=dict(effort="low"),
                max_output_tokens=128,
                store=False,
            ),
        )
        self.assertEqual(self.http.call_args.kwargs["timeout"], 18)
        self.assertNotIn("FAKE-KEY", str(state))
        self.assertNotIn("private", str(state))
        self.assertEqual(before, self.db.runtime(self.a, dict(self.db.active())[self.a]))
        self.check(3600 * 3)
        self.assertEqual(self.http.call_count, 3)
        self.assertEqual(len(self.wire.sent), 1)
        self.assertEqual(self.status(self.b)["recovery"]["minutes"], 0)
        self.say(2, "follow up")
        self.assertEqual(self.http.call_args.args[0], URL + "/responses")
        self.assertIn("private a", str(self.http.call_args.args[2]))
        self.assertIn("secret question", str(self.http.call_args.args[2]))
        self.assertEqual(len(self.wire.sent), 2)
        self.assertEqual(self.status()["limit"], "")

    def test_no_balance_guess_failed_checks_do_not_unstick_or_send(self):
        self.fallback()
        for outcome in ("quota", "rate", "offline", "busy", "auth", "invalid"):
            self.failure = Failure(outcome)
            self.check(86400)
            status = self.status()
            self.assertTrue(status["active"])
            self.assertEqual(status["recovery"]["result"], outcome)
            count = self.http.call_count
            self.check(0)
            self.assertEqual(count, self.http.call_count)
        self.assertEqual(len(self.wire.sent), 1)
        self.failure = None
        self.check(86400)
        self.assertFalse(self.status()["exhausted"])

    def test_do_not_accept_incomplete_or_unexpected_success(self):
        self.fallback()
        for result in (
            {},
            answer("no"),
            answer(model="other"),
            answer(output=[]),
            answer(status="incomplete"),
            answer(error={"code": "insufficient_quota"}),
            answer(output=[None]),
            answer(object="different"),
            answer(
                output=[
                    {
                        "type": "message",
                        "role": "user",
                        "content": [{"type": "output_text", "text": "OK"}],
                    }
                ]
            ),
        ):
            self.result = result
            self.check(7200)
            self.assertTrue(self.status()["exhausted"])
        self.result = answer("OK.", model=MODEL + "-2026-11-01")
        self.check(7200)
        self.assertFalse(self.status()["exhausted"])

    def test_cooldown_survives_reopen_enable_disable_and_manual_reset(self):
        self.fallback()
        self.failure = Failure("rate", retry_after=7800)
        self.check()
        self.assertEqual(self.status()["recovery"]["next"], self.now + 7800)
        self.app.budgets = self.book = BudgetBook(self.db)
        self.app.recovery = Recovery(self.book, self.app.model)
        self.set_policy(returnMinutes=15)
        self.check(7799)
        self.assertEqual(self.http.call_count, 3)
        self.check(1)
        self.assertEqual(self.http.call_count, 4)
        self.set_policy(returnMinutes=0)
        self.check(9999)
        self.assertTrue(self.status()["exhausted"])
        self.assertEqual(self.http.call_count, 4)
        self.set_policy()
        self.change("resetRoute")
        self.check()
        self.assertEqual(self.http.call_count, 4)
        self.assertEqual(self.status()["recovery"]["next"], 0)

    def test_only_consented_local_route_and_supported_frequency(self):
        for invalid in (-1, True, 1, 900, 30.0, None, "30"):
            with self.assertRaises(Problem):
                self.set_policy(returnMinutes=invalid)
        with self.assertRaises(Problem):
            self.set_policy(consent=False)
        with self.assertRaises(Problem):
            self.set_policy(backup=None)
        with self.assertRaises(Problem):
            self.set_policy(backup=dict(connection=dict(provider="same", model="second")))
        with self.assertRaises(Failure):
            self.app.model.check_openai({**self.cfg, "base": LOCAL}, 128)
        with self.assertRaises(Failure):
            self.app.model.check_openai({**self.cfg, "provider": "responses"}, 128)
        with self.assertRaises(Failure):
            self.app.model.check_openai(self.cfg, 1000)
        self.assertFalse(self.http.called)
        self.assertEqual(_retry_delay({"retry-after-ms": "90201", "Retry-After": "84"}), 91)

    def test_demo_pause_month_roll_and_person_isolation(self):
        self.set_policy(self.b)
        self.fallback()
        self.db.demo = True
        self.check()
        self.assertEqual(self.http.call_count, 2)
        self.db.demo = False
        self.db.manage(self.a, 3, "pause")
        self.check(86400 * 38)
        self.assertEqual(self.http.call_count, 2)
        self.assertEqual(self.status(self.b)["recovery"]["checks"], 0)
        self.db.manage(self.a, 4, "start")
        self.check(0)
        self.assertEqual(self.status()["recovery"]["checks"], 1)
        self.assertFalse(self.status()["exhausted"])
        self.assertEqual(self.http.call_count, 3)

    def test_slow_check_does_not_block_last_local_answer_or_reenable_it(self):
        self.fallback()
        self.now += 1800
        started = Event()
        release = Event()
        waiting = Event()
        finish = Event()

        def slow(url, headers, body, **params):
            if url.startswith(LOCAL):
                waiting.set()
                self.assertTrue(finish.wait(4))
            else:
                started.set()
                self.assertTrue(release.wait(4))
            return self.route(url, headers, body, **params)

        self.http.side_effect = slow
        with ThreadPoolExecutor(max_workers=3) as pool:
            checker = pool.submit(self.app.check_recovery)
            try:
                self.assertTrue(started.wait(2))
                self.assertTrue(self.status()["recovery"]["checking"])
                self.app.check_recovery()
                with self.assertRaises(Problem):
                    self.set_policy()
                local = pool.submit(self.say, 2)
                self.assertTrue(waiting.wait(2))
                release.set()
                checker.result(timeout=2)
                self.assertFalse(self.status()["exhausted"])
            finally:
                release.set()
                finish.set()
            local.result(timeout=3)
        self.assertFalse(self.status()["active"])
        self.assertEqual(self.http.call_count, 4)
        self.assertEqual(len(self.wire.sent), 2)
        self.local = False
        self.say(3)
        self.assertEqual(len(self.wire.sent), 3)
        self.assertEqual(self.http.call_args.args[0], URL + "/responses")

    def test_pause_while_checking_discards_late_response(self):
        self.fallback()

        def pause(*args, **kwargs):
            self.db.manage(self.a, 3, "pause")
            return answer()

        self.http.side_effect = pause
        self.check()
        self.assertTrue(self.status()["exhausted"])
        self.assertEqual(self.status()["recovery"]["result"], "changed")
        self.assertEqual(self.status()["spent"], "0.000216")

    def test_budget_protects_probes_and_manual_key_stays_on_primary(self):
        self.set_policy(limit="1")
        self.fallback()
        self.change("reconcile", amount="0.9999")
        self.check()
        self.assertEqual(self.status()["recovery"]["result"], "budget")
        self.assertEqual(self.http.call_count, 2)
        self.change("reconcile", amount="0")
        self.check()
        self.assertFalse(self.status()["exhausted"])
        self.assertEqual(self.http.call_count, 3)
        with patch.object(self.app.model, "http", return_value=answer()) as direct:
            self.app.model.check_openai(
                dict(provider="openai", base=URL, model=MODEL, secret="synthetic"), 128
            )
            self.assertEqual(direct.call_args.args[1]["Authorization"], "Bearer synthetic")

    def test_restart_inflight_preserves_reservation_and_delay(self):
        self.set_policy(limit="1")
        self.fallback()
        self.now += 1800
        self.assertIsNotNone(self.app.recovery._claim(self.a, self.cfg, lambda: True))
        self.app.budgets = self.book = BudgetBook(self.db)
        self.app.recovery = Recovery(self.book, self.app.model)
        status = self.status()
        self.assertEqual(status["unknown"], 1)
        self.assertGreater(float(status["reserved"]), 0)
        self.assertEqual(status["recovery"]["result"], "interrupted")
        self.check(1799)
        self.assertEqual(self.http.call_count, 2)
        self.check(1)
        self.assertEqual(self.http.call_count, 3)
        self.assertEqual(self.status()["unknown"], 1)
        self.assertEqual(self.status()["reserved"], status["reserved"])

    def test_thread_started_once_stops_with_app(self):
        with patch.object(self.app, "_sync"):
            self.app.begin()
            watcher = self.app.check_thread
            self.app.begin()
            self.assertIs(watcher, self.app.check_thread)
            self.app.close()
            watcher.join(timeout=1)
            self.assertFalse(watcher.is_alive())
            self.assertFalse(self.http.called)
