"""Deterministic tests, using fake identities and in-memory providers only."""

from pathlib import Path
import unittest
from unittest.mock import Mock

from family_ai.providers import Problem, Failure
from family_ai.store import Store
from family_ai.vault import DemoVault
from family_ai.service import FamilyService
from family_ai.wechat import HOME

NOW = 1798700000
DUMMY = "test-value-local"


def config(name, **change):
    return dict(
        dict(
            name=name,
            provider="local",
            base="http://127.0.0.1:8877/v1",
            model="demo",
            effort="auto",
            memoryOK=True,
            remember=True,
        ),
        **change,
    )


def binding(name):
    return dict(bot="bot-" + name, peer="peer-" + name, base=HOME, token="test-binding-" + name)


def raw(name, text="你好", i=1, **values):
    return dict(
        dict(
            from_user_id="peer-" + name,
            to_user_id="bot-" + name,
            create_time_ms=(NOW + 4) * 1000,
            message_type=1,
            message_id=i,
            context_token="ctx-" + name,
            item_list=[dict(type=1, text_item=dict(text=text))],
        ),
        **values,
    )


class Wire:
    def __init__(self):
        self.rows = {}
        self.seen = []
        self.sent = []
        self.result = "accepted"

    def poll(self, b, cursor):
        self.seen.append((b["bot"], cursor))
        return "next", self.rows.get(b["bot"], [])

    def send(self, b, ctx, src, index, part):
        self.sent.append((b["peer"], ctx, src, index, part))
        return self.result


class FakeModel:
    def __init__(self):
        self.rows = []
        self.effect = None

    def generate(self, cfg, text, turns, photo):
        self.rows.append((cfg, text, turns, photo))
        if self.effect:
            return self.effect(cfg, text)
        return cfg["memory"] + " " + text, 7


class Cases(unittest.TestCase):
    def setUp(self):
        self.now = NOW
        self.store = Store(
            demo=True,
            clock=lambda: self.now,
            protected=("预留",),
            reserved=lambda bot, peer: bot == "bot-reserved" or peer == "peer-reserved",
        )
        self.wire = Wire()
        self.ai = FakeModel()
        self.app = FamilyService(self.store, wx=self.wire, model=self.ai)
        self.app.photos = True

    def tearDown(self):
        self.app.close()

    def make(self, name, **extra):
        p = self.store.save("", 0, config(name, **extra))
        self.store.bind(p, 1, binding(name))
        self.store.manage(p, 2, "start")
        return p, self.store.active()[-1][1]

    def test_empty_paused_and_no_network(self):
        a = self.store.save("", 0, config("一"))
        d = self.store.detail(a)
        self.assertTrue(d["ready"])
        self.assertFalse(d["bound"] or d["enabled"])
        self.assertEqual(self.store.active(), [])
        self.assertEqual(self.wire.seen, [])
        with self.assertRaises(Problem):
            self.store.manage(a, 1, "start")

    def test_distinct_model_and_memory(self):
        a, x = self.make("甲", model="demo-one", memory="甲的例子", effort="low")
        b, y = self.make(
            "乙",
            model="demo-two",
            memory="乙的例子",
            effort="high",
            base="http://localhost:8008/v1",
        )
        self.wire.rows = {
            "bot-甲": [raw("甲"), raw("乙"), raw("甲", room_id="group", message_id=5)],
            "bot-乙": [raw("乙"), raw("甲")],
        }
        self.app.cycle(a, x)
        self.app.cycle(b, y)
        self.assertEqual(
            [(r[0], r[1], r[4]) for r in self.wire.sent],
            [("peer-甲", "ctx-甲", "甲的例子 你好"), ("peer-乙", "ctx-乙", "乙的例子 你好")],
        )
        self.assertEqual(
            [(r[0]["model"], r[0]["effort"]) for r in self.ai.rows],
            [("demo-one", "low"), ("demo-two", "high")],
        )
        self.assertNotIn("乙的例子", str(self.store.runtime(a, x)))
        self.assertNotIn("甲的例子", str(self.store.runtime(b, y)))
        self.assertEqual(self.store.detail(a)["tokens"], 7)

    def test_duplicate_delivery_across_restart_cycle(self):
        a, x = self.make("a")
        self.wire.rows = {"bot-a": [raw("a"), raw("a")]}
        self.app.cycle(a, x)
        self.app.cycle(a, x)
        self.assertEqual(len(self.wire.sent), 1)
        self.assertEqual(self.wire.seen, [("bot-a", ""), ("bot-a", "next")])

    def test_cannot_rebind_existing_peer_or_legacy(self):
        self.make("a")
        for field in ["bot", "peer"]:
            b = self.store.save("", 0, config("b" + field))
            swap = binding("b")
            swap[field] = binding("a")[field]
            with self.assertRaises(Problem):
                self.store.bind(b, 1, swap)
            with self.assertRaises(Problem):
                self.store.bind(b, 1, binding("reserved"))

    def test_names_are_unique_and_normalized(self):
        self.store.save("", 0, config("A"))
        for name in ["a", " Ａ ", "预留", "", "\u202eInvalid"]:
            with self.subTest(name=name), self.assertRaises(Problem):
                self.store.save("", 0, config(name))

    def test_revisions_and_no_cross_write(self):
        a, x = self.make("a", memory="persist")
        b, y = self.make("b")
        self.store.save(a, 3, config("a", effort="high", memory="persist"))
        with self.assertRaises(Problem):
            self.store.save(a, 3, config("a", memory="old"))
        self.assertFalse(self.store.current(a, x))
        self.assertTrue(self.store.current(b, y))
        self.assertEqual(self.store.detail(a)["memory"], "persist")
        self.assertNotIn("memory", self.store.people()[0])

    def test_pausing_during_inference_blocks_send(self):
        a, x = self.make("a")

        def pause(cfg, text):
            self.store.manage(a, 3, "pause")
            return ("cancelled", 4)

        self.ai.effect = pause
        self.wire.rows = {"bot-a": [raw("a")]}
        self.app.cycle(a, x)
        self.assertEqual(self.wire.sent, [])

    def test_recipient_can_stop(self):
        a, x = self.make("a")
        self.wire.rows = {"bot-a": [raw("a", "停止服务"), raw("a", i=2)]}
        self.app.cycle(a, x)
        self.assertFalse(self.store.detail(a)["enabled"])
        self.assertFalse(self.ai.rows)
        self.assertFalse(self.wire.sent)

    def test_stop_in_same_batch_preempts_earlier_requests(self):
        a, x = self.make("a")
        b, y = self.make("b")
        self.wire.rows = {"bot-a": [raw("a"), raw("a", "停止服务", 2)]}
        self.app.cycle(a, x)
        self.assertEqual(self.store.detail(a)["state"], "revoked")
        self.assertFalse(self.ai.rows)
        self.assertFalse(self.wire.sent)
        self.assertTrue(self.store.current(b, y))

    def test_wrong_and_stale_stop_cannot_revoke(self):
        a, x = self.make("a")
        self.wire.rows = {
            "bot-a": [
                raw("b", "停止服务"),
                raw("a", "停止服务", 2, create_time_ms=(NOW - 60) * 1000),
                raw("a", "停止服务", 3, chat_room_id="room"),
                raw("a", i=4),
            ]
        }
        self.app.cycle(a, x)
        self.assertTrue(self.store.current(a, x))
        self.assertEqual(len(self.wire.sent), 1)

    def test_transcript_cannot_mutate_or_disclose_memory(self):
        a, x = self.make("a", memory="personal note", voice=True)
        self.wire.rows = {
            "bot-a": [
                raw("a", i=i, item_list=[dict(type=3, voice_item=dict(text=t))])
                for i, t in enumerate(["清空记忆", "记住：新的内容", "查看记忆"], start=1)
            ]
        }
        self.app.cycle(a, x)
        self.assertFalse(self.ai.rows)
        self.assertEqual(self.store.detail(a)["memory"], "personal note")
        self.assertEqual(len(self.wire.sent), 3)
        self.assertTrue(all("请把这条记忆指令用文字" in v[-1] for v in self.wire.sent))

    def test_malformed_item_cannot_block_the_next_message(self):
        a, x = self.make("a")
        self.wire.rows = {
            "bot-a": [
                raw("a", item_list=24),
                raw("a", i=2, item_list=[{"type": []}]),
                raw("a", i=3),
            ]
        }
        self.app.cycle(a, x)
        self.assertEqual(len(self.wire.sent), 1)
        self.assertEqual(len(self.ai.rows), 1)

    def test_member_commands_skip_model(self):
        a, x = self.make("a")
        self.wire.rows = {
            "bot-a": [raw("a", "记住：喜欢中文"), raw("a", "查看记忆", 2), raw("a", "清空记忆", 3)]
        }
        self.app.cycle(a, x)
        self.assertEqual(self.wire.sent[1][-1], "喜欢中文")
        self.assertFalse(self.ai.rows)
        self.assertEqual(self.store.detail(a)["memory"], "")
        self.assertEqual(self.store.detail(a)["recent"], 0)

    def test_old_unattributed_or_group_messages(self):
        a, x = self.make("a")
        self.wire.rows = {
            "bot-a": [
                raw("a", create_time_ms=NOW * 1000),
                raw("a", i=2, context_token=""),
                raw("a", i=3, to_user_id="other"),
                raw("a", i=4, chat_room_id="g"),
                raw("a", i=5, create_time_ms=0),
                raw("a", i=6, create_time_ms=(NOW + 90) * 1000),
            ]
        }
        self.app.cycle(a, x)
        self.assertFalse(self.ai.rows)

    def test_media_disabled_does_not_read(self):
        a, x = self.make("a")
        self.app.download = Mock(side_effect=AssertionError("media accessed"))
        self.wire.rows = {
            "bot-a": [
                raw(
                    "a",
                    item_list=[
                        dict(type=3, voice_item={"text": "voice"}),
                        dict(type=2, image_item={"media": {"aes_key": "example"}}),
                    ],
                )
            ]
        }
        self.app.cycle(a, x)
        self.assertFalse(self.ai.rows)
        self.app.download.assert_not_called()

    def test_voice_and_image_routes(self):
        a, x = self.make("a", voice=True, images=True)
        self.app.download = Mock(return_value="data:image/jpeg;base64,AA==")
        self.wire.rows = {
            "bot-a": [
                raw(
                    "a",
                    item_list=[
                        dict(type=3, voice_item={"text": "voice"}),
                        dict(type=2, image_item={"media": {"aes_key": "example"}}),
                    ],
                )
            ]
        }
        self.app.cycle(a, x)
        self.assertEqual(self.ai.rows[0][1], "voice")
        self.assertTrue(self.ai.rows[0][3].startswith("data:image/"))
        self.assertNotIn("base64", str(self.store.runtime(a, x)))

    def test_uncertain_result_is_not_retried(self):
        a, x = self.make("a")
        self.wire.rows = {"bot-a": [raw("a")]}
        self.wire.result = "uncertain"
        self.app.cycle(a, x)
        self.app.cycle(a, x)
        self.assertEqual(len(self.wire.sent), 1)
        self.assertEqual(self.store.detail(a)["unknown"], 1)
        self.assertEqual(self.store.detail(a)["accepted"], 0)

    def test_3_parts_are_all_required(self):
        a, x = self.make("a")
        self.wire.rows = {"bot-a": [raw("a")]}
        self.ai.effect = lambda cfg, text: ("家" * 3110, 21)
        self.app.cycle(a, x)
        self.assertEqual([len(p[-1]) for p in self.wire.sent], [1166, 1166, 778])
        self.assertEqual(self.store.detail(a)["accepted"], 1)
        self.assertEqual(self.store.detail(a)["calls"], 1)
        self.assertEqual(self.store.detail(a)["tokens"], 21)

    def test_one_quota_error_only_pauses_that_person(self):
        a, x = self.make("a")
        b, y = self.make("b")
        self.wire.rows = {"bot-a": [raw("a")], "bot-b": [raw("b")]}

        def generate(cfg, text):
            if cfg["name"] == "a":
                raise Failure("quota")
            return ("ok", 2)

        self.ai.effect = generate
        self.app.cycle(a, x)
        self.app.cycle(b, y)
        self.assertFalse(self.store.current(a, x))
        self.assertTrue(self.store.current(b, y))
        self.assertEqual(self.store.detail(a)["state"], "quota")
        self.assertEqual(len(self.wire.sent), 1)

    def test_delete_has_no_cascade_across_members(self):
        a, x = self.make("a")
        b, y = self.make("b")
        with self.assertRaises(Problem):
            self.store.manage(a, 3, "delete")
        self.store.manage(a, 3, "pause")
        self.store.manage(a, 4, "delete")
        self.assertEqual([p["id"] for p in self.store.people()], [b])
        self.assertTrue(self.store.current(b, y))

    def test_demo_guard(self):
        with self.assertRaises(ValueError):
            Store(Path.cwd(), vault=DemoVault())
        with self.assertRaises(Problem):
            self.store.save("", 0, config("A", secret=DUMMY))

    def test_confirmation_is_explicit(self):
        a, x = self.make("a")
        self.assertFalse(self.app.dispatch(dict(action="clear", id=a, revision=3))["ok"])
        self.assertFalse(
            self.app.dispatch(dict(action="bind", id=a, revision=3, payload="x"))["ok"]
        )
        self.assertFalse(self.app.dispatch(dict(action="save", id=a, revision=None))["ok"])
