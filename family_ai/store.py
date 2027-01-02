"""A narrow transaction boundary for identity, model settings, consent and delivery state."""

import contextlib
import hashlib
import json
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path

from .instance import Lease
from .providers import canonical, clean, profile, ready, Problem
from .vault import DemoVault, WindowsVault

LIMIT = 40
STATUSES = {
    "draft": "待完善",
    "bound": "已绑定，待开启",
    "idle": "已暂停",
    "active": "等待新消息",
    "online": "微信在线",
    "auth": "请核对 API 授权",
    "session": "需要重新绑定微信",
    "rate": "暂时限流",
    "quota": "API 额度不足",
    "budget": "本月预算需核对",
    "busy": "模型暂时繁忙",
    "busy_budget": "费用核对中",
    "invalid": "请核对模型与强度",
    "format": "模型没有返回可用文本",
    "offline": "连接异常",
    "clock": "来信时间异常",
    "media": "附件未就绪",
    "unsupported": "消息类型未启用",
    "uncertain": "有发送结果待确认",
    "failure": "请检查连接",
    "revoked": "本人已要求停止",
    "new": "待绑定微信",
    "interrupted": "上次处理被中断",
    "rejected": "微信没有受理",
    "changed": "配置已更新，待开启",
}


def tag(value):
    return hashlib.sha256(value.encode("utf8")).hexdigest()


def unique_id():
    return secrets.token_hex(16)


class Store:
    """One service instance owns the database. Cross-process exclusion is handled at startup."""

    def __init__(
        self,
        directory=None,
        *,
        demo=False,
        clock=time.time,
        vault=None,
        sponsor=False,
        protected=(),
        reserved=None,
    ):
        self.lock = threading.RLock()
        self.clock = clock
        self.demo = demo
        self.sponsor = sponsor
        self.protected = {canonical(n) for n in protected}
        self.reserved = reserved or (lambda bot, peer: False)
        self.vault = vault or (DemoVault() if demo else WindowsVault())
        self.lease = None
        if demo:
            db = ":memory:"
        else:
            if getattr(self.vault, "in_memory_only", False):
                raise ValueError("The in-memory test vault cannot save to disk")
            directory = Path(directory)
            if not directory.is_absolute() or directory.resolve() != directory:
                raise Problem("数据目录不正确。")
            directory.mkdir(parents=True, exist_ok=True)
            self.lease = Lease("db:" + str(directory).casefold())
            db = directory / "family.sqlite3"
            for suffix in ("", "-journal", "-wal", "-shm"):
                f = Path(str(db) + suffix)
                if f.resolve() != f or (f.exists() and (not f.is_file() or f.stat().st_nlink != 1)):
                    raise Problem("数据文件必须在专用目录内。")
        self.db = sqlite3.connect(db, timeout=3, check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA secure_delete=ON")
        self.db.row_factory = sqlite3.Row
        if self.db.execute("pragma user_version").fetchone()[0] not in (0, 1):
            raise Problem("数据库版本不匹配，请升级程序。")
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS people(
            id TEXT PRIMARY KEY, revision INTEGER NOT NULL, generation INTEGER NOT NULL,
            enabled INTEGER DEFAULT 0 NOT NULL, since REAL NOT NULL DEFAULT 0,
            label TEXT UNIQUE NOT NULL, bot TEXT UNIQUE, peer TEXT UNIQUE,
            data BLOB NOT NULL, state TEXT NOT NULL, calls INTEGER NOT NULL DEFAULT 0,
            tokens INTEGER NOT NULL DEFAULT 0, accepted INTEGER NOT NULL DEFAULT 0,
            updated INTEGER NOT NULL DEFAULT 0
          );
          CREATE TABLE IF NOT EXISTS inbox(
            person TEXT NOT NULL REFERENCES people(id) ON DELETE CASCADE,
            generation INTEGER NOT NULL, source TEXT NOT NULL,
            state TEXT NOT NULL, received INTEGER NOT NULL,
            data BLOB, pieces INTEGER NOT NULL DEFAULT 0, delivered INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (person,generation,source)
          );
          CREATE INDEX IF NOT EXISTS work_queue ON inbox(person,generation,state);
          CREATE TABLE IF NOT EXISTS budgets(
            person TEXT PRIMARY KEY, data BLOB NOT NULL
          );
          CREATE TABLE IF NOT EXISTS host_notes(
            id TEXT PRIMARY KEY, revision INTEGER NOT NULL, data BLOB NOT NULL
          );
          PRAGMA user_version=1;
        """)
        with self.tx() as c:
            c.execute("""UPDATE people SET state='interrupted' WHERE id IN
                         (SELECT person FROM inbox WHERE state IN ('sending','generating'))""")
            c.execute(
                "UPDATE inbox SET state='uncertain',data=NULL WHERE state IN ('sending','generating')"
            )

    @contextlib.contextmanager
    def tx(self):
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                yield self.db
            except BaseException:
                self.db.rollback()
                raise
            else:
                self.db.commit()

    def close(self):
        with self.lock:
            self.db.close()
            if self.lease:
                self.lease.close()

    def _read(self, c, person, rev=None):
        if not isinstance(person, str) or not re.fullmatch(r"[0-9a-f]{32}", person):
            raise Problem("请选择家人。")
        r = c.execute("SELECT * FROM people WHERE id=?", (person,)).fetchone()
        if not r:
            raise Problem("找不到这位家人，请刷新。")
        if rev is not None and (type(rev) is not int or rev != r["revision"]):
            raise Problem("这份设置刚刚有变化，请重新打开后再操作。")
        return r, self.vault.open(person, r["data"])

    def _write(self, c, person, data):
        c.execute("UPDATE people SET data=? WHERE id=?", (self.vault.seal(person, data), person))

    def _view(self, r, d, detail):
        cfg = d["cfg"]
        item = dict(
            id=r["id"],
            revision=r["revision"],
            name=cfg["name"],
            provider=cfg["provider"],
            model=cfg["model"],
            effort=cfg["effort"],
            ready=ready(cfg),
            bound=bool(r["bot"]),
            enabled=bool(r["enabled"]),
            state=r["state"],
            status=STATUSES.get(r["state"], "请检查连接"),
            updated=r["updated"],
            calls=r["calls"],
            tokens=r["tokens"],
            accepted=r["accepted"],
        )
        if detail:
            item.update(
                base=cfg["base"],
                hasKey=bool(cfg["secret"]),
                memory=cfg["memory"],
                remember=cfg["remember"],
                voice=cfg["voice"],
                images=cfg["images"],
                web=cfg.get("web", False),
                webAuto=cfg.get("webAuto", False),
                recent=len(d["turns"]),
            )
        return item

    def people(self):
        with self.lock:
            return [
                self._view(r, self.vault.open(r["id"], r["data"]), False)
                for r in self.db.execute("SELECT * FROM people ORDER BY rowid")
            ]

    def detail(self, person):
        with self.lock:
            r, d = self._read(self.db, person)
            view = self._view(r, d, True)
            view["unknown"] = self.db.execute(
                "SELECT COUNT(*) FROM inbox WHERE person=? AND state='uncertain'", (person,)
            ).fetchone()[0]
            return view

    def config(self, person, rev):
        with self.lock:
            return self._read(self.db, person, rev)[1]["cfg"]

    def active(self):
        with self.lock:
            return [
                (r[0], r[1])
                for r in self.db.execute("SELECT id,generation FROM people WHERE enabled=1")
            ]

    @staticmethod
    def _cancel(c, person):
        c.execute(
            """UPDATE inbox SET state=CASE WHEN state='sending' THEN 'uncertain' ELSE 'cancelled' END,
            data=NULL WHERE person=? AND state IN ('queued','generating','sending')""",
            (person,),
        )

    def save(self, person, rev, data):
        if not isinstance(data, dict):
            raise Problem("请检查家人设置。")
        with self.tx() as c:
            if not person:
                if rev != 0 or person != "" or type(rev) is not int:
                    raise Problem("请重新打开添加页面。")
                if c.execute("SELECT count(*) FROM people").fetchone()[0] >= LIMIT:
                    raise Problem("本机成员数量已达到上限。")
                person = unique_id()
                d = dict(cfg={}, turns=[], binding=None, cursor="")
                r = None
            else:
                if type(rev) is not int:
                    raise Problem("请重新打开家人设置。")
                r, d = self._read(c, person, rev)
            old = d["cfg"]
            cfg = profile(data, old, self.sponsor)
            folded = canonical(cfg["name"])
            if (
                folded in self.protected
                or c.execute(
                    "SELECT 1 FROM people WHERE label=? AND id<>?", (tag(folded), person)
                ).fetchone()
            ):
                raise Problem("这个称呼已在使用，请换一个方便区分的称呼。")
            if self.demo and cfg["secret"]:
                raise Problem("演示中请勿输入真实密钥。")
            if r and cfg == old and not data.get("clearRecent"):
                return person
            if (
                not cfg["remember"]
                or data.get("clearRecent")
                or any(
                    cfg[k] != old.get(k) for k in ("base", "provider", "secret", "memory", "name")
                )
            ):
                d["turns"] = []
            d["cfg"] = cfg
            if not r:
                c.execute(
                    """INSERT INTO people(id,revision,generation,label,data,state)
                    VALUES(?,1,1,?,?,?)""",
                    (
                        person,
                        tag(folded),
                        self.vault.seal(person, d),
                        "new" if ready(cfg) else "draft",
                    ),
                )
            else:
                self._cancel(c, person)
                state = "draft" if not ready(cfg) else "changed" if r["bot"] else "new"
                c.execute(
                    """UPDATE people SET label=?,revision=revision+1,enabled=0,
                    generation=generation+1,state=? WHERE id=?""",
                    (tag(folded), state, person),
                )
                self._write(c, person, d)
        return person

    def host_memory(self, label, update=None, rev=None):
        """Optional additional memory for an existing assistant. Never reads its other files."""
        if not label:
            raise Problem("该入口不可用。")
        key = tag("host:" + label)
        with self.tx() as c:
            row = c.execute("SELECT revision,data FROM host_notes WHERE id=?", (key,)).fetchone()
            value = self.vault.open(key, row[1]) if row else ""
            old = row[0] if row else 0
            if update is not None:
                if type(rev) is not int or rev != old:
                    raise Problem("记忆已经变化，请重新打开。")
                value = clean(update, 4000, multiline=True)
                old += 1
                c.execute(
                    "INSERT OR REPLACE INTO host_notes VALUES(?,?,?)",
                    (key, old, self.vault.seal(key, value)),
                )
            return dict(memory=value, revision=old)

    def bind(self, person, rev, binding):
        # Called only by the pairing process, never from an untrusted UI payload.
        if type(rev) is not int or not all(
            isinstance(binding.get(n), str) and binding[n] for n in ("bot", "peer", "token", "base")
        ):
            raise Problem("微信没有返回完整的绑定信息，请重新扫码。")
        bot, peer = binding["bot"], binding["peer"]
        if self.reserved(bot, peer):
            raise Problem("这个微信已在使用中，原来的接收不会换到这里。")
        with self.tx() as c:
            r, d = self._read(c, person, rev)
            if r["bot"] or r["enabled"]:
                raise Problem("请先解除当前绑定。")
            if c.execute(
                "SELECT 1 FROM people WHERE bot=? OR peer=?", (tag(bot), tag(peer))
            ).fetchone():
                raise Problem("这个微信已绑定其他成员。")
            self._cancel(c, person)
            d.update(binding=dict(binding), cursor="", turns=[])
            c.execute(
                """UPDATE people SET generation=generation+1,revision=revision+1,
                state='bound',enabled=0,bot=?,peer=? WHERE id=?""",
                (tag(bot), tag(peer), person),
            )
            self._write(c, person, d)

    def manage(self, person, rev, action):
        if type(rev) is not int:
            raise Problem("请重新打开设置。")
        with self.tx() as c:
            r, d = self._read(c, person, rev)
            b = d["binding"]
            if action == "delete":
                if r["enabled"]:
                    raise Problem("请先暂停该成员。")
                c.execute("DELETE FROM budgets WHERE person=?", (person,))
                c.execute("DELETE FROM people WHERE id=?", (person,))
                return
            if action == "start":
                if (
                    r["enabled"]
                    or not b
                    or not ready(d["cfg"])
                    or self.reserved(b["bot"], b["peer"])
                ):
                    raise Problem("请检查绑定、密钥和模型。")
                if d["cfg"]["provider"] == "sponsor" and not self.sponsor:
                    raise Problem("原付费连接在此设备上不可用。")
                state = "active"
            elif action == "pause":
                state = "idle"
            elif action == "unbind":
                if r["enabled"]:
                    raise Problem("请先暂停该成员。")
                state = "new" if ready(d["cfg"]) else "draft"
                d.update(binding=None, cursor="", turns=[])
                c.execute("UPDATE people SET bot=NULL,peer=NULL WHERE id=?", (person,))
                self._write(c, person, d)
            elif action == "clear":
                d["turns"] = []
                d["cfg"]["memory"] = ""
                state = "idle" if b else "new" if ready(d["cfg"]) else "draft"
                self._write(c, person, d)
            else:
                raise Problem("请选择可用的操作。")
            self._cancel(c, person)
            c.execute(
                """UPDATE people SET revision=revision+1, generation=generation+1, enabled=?,
                since=?, state=? WHERE id=?""",
                (int(action == "start"), self.clock(), state, person),
            )

    def current(self, person, gen):
        with self.lock:
            r = self.db.execute(
                "SELECT enabled,generation FROM people WHERE id=?", (person,)
            ).fetchone()
            return bool(r and r[0] and r[1] == gen)

    def runtime(self, person, gen):
        with self.lock:
            if not self.current(person, gen):
                return None
            r, d = self._read(self.db, person)
            return d

    def mark(self, person, gen, state, *, stop=False):
        if state not in STATUSES:
            state = "failure"
        with self.tx() as c:
            if not self.current(person, gen):
                return
            if stop:
                self._cancel(c, person)
                c.execute(
                    """UPDATE people SET enabled=0, generation=generation+1,
                            revision=revision+1,state=? WHERE id=?""",
                    (state, person),
                )
            elif state == "online":
                c.execute(
                    """UPDATE people SET state='online' WHERE id=?
                             AND state IN ('active','offline')""",
                    (person,),
                )
            else:
                c.execute("UPDATE people SET state=? WHERE id=?", (state, person))

    def ingest(self, person, gen, cursor, events):
        """Commit the whole incoming batch and cursor together before any model call."""
        now = self.clock()
        with self.tx() as c:
            if not self.current(person, gen):
                return 0
            r, d = self._read(c, person)
            b = d["binding"]
            count = 0
            stop = False
            for event in events:
                if (
                    event.get("peer") != b["peer"]
                    or event.get("bot") != b["bot"]
                    or not event.get("id")
                ):
                    continue
                source = tag(json.dumps([b["bot"], b["peer"], event["id"]], separators=(",", ":")))
                if c.execute(
                    "SELECT 1 FROM inbox WHERE person=? AND source=?", (person, source)
                ).fetchone():
                    continue
                stamp = event.get("time", 0)
                in_time = (
                    isinstance(stamp, (int, float))
                    and max(r["since"], now - 600) < stamp <= now + 60
                )
                ok = bool(in_time and event.get("context") and not event.get("skip"))
                c.execute(
                    """INSERT INTO inbox(person,generation,source,state,received,data)
                             VALUES(?,?,?,?,?,?)""",
                    (
                        person,
                        gen,
                        source,
                        "queued" if ok else "skipped",
                        int(now),
                        self.vault.seal(person + source, event) if ok else None,
                    ),
                )
                if ok:
                    count += 1
                    stop |= bool(event.get("stop"))
                elif not in_time and (not stamp or stamp > now + 60):
                    c.execute("UPDATE people SET state='clock' WHERE id=?", (person,))
                elif event.get("skip"):
                    c.execute("UPDATE people SET state='unsupported' WHERE id=?", (person,))
            if cursor and isinstance(cursor, str) and cursor != d["cursor"]:
                if len(cursor) > 131072:
                    raise Problem("微信进度记录异常。")
                d["cursor"] = cursor
                self._write(c, person, d)
            c.execute(
                "DELETE FROM inbox WHERE person=? AND received<? AND data IS NULL AND state<>'uncertain'",
                (person, int(now) - 30 * 86400),
            )
            # A current stop in this batch takes precedence over any unsent request.
            if stop:
                self._cancel(c, person)
                c.execute(
                    """UPDATE people SET enabled=0, generation=generation+1,
                       revision=revision+1,state='revoked' WHERE id=?""",
                    (person,),
                )
                return 0
            return count

    def take(self, person, gen):
        with self.tx() as c:
            if not self.current(person, gen):
                return None
            while True:
                msg = c.execute(
                    """SELECT * FROM inbox WHERE person=? AND generation=?
                    AND state='queued' ORDER BY rowid LIMIT 1""",
                    (person, gen),
                ).fetchone()
                if not msg:
                    return None
                source = msg["source"]
                event = self.vault.open(person + source, msg["data"])
                if not -60 <= self.clock() - event["time"] <= 600:
                    c.execute(
                        "UPDATE inbox SET state='skipped',data=NULL WHERE person=? AND source=?",
                        (person, source),
                    )
                    continue
                c.execute(
                    "UPDATE inbox SET state='generating' WHERE person=? AND source=?",
                    (person, source),
                )
                return source, event, self._read(c, person)[1]

    def abandon(self, person, gen, source, state):
        with self.tx() as c:
            if not self.current(person, gen):
                return
            state = state if state in STATUSES else "failure"
            c.execute(
                "UPDATE inbox SET state=?,data=NULL WHERE person=? AND generation=? AND source=?",
                (state, person, gen, source),
            )
            c.execute("UPDATE people SET state=? WHERE id=?", (state, person))

    def plan(
        self, person, gen, source, text, answer, parts, tokens, *, is_model=True, prior_calls=0
    ):
        with self.tx() as c:
            if not self.current(person, gen) or not parts or "".join(parts) != answer:
                return False
            bundle = self.vault.seal(person + source, dict(text=text, answer=answer, parts=parts))
            rows = c.execute(
                """UPDATE inbox SET state='sending',data=?,pieces=?
                WHERE person=? AND generation=? AND source=? AND state='generating'""",
                (bundle, len(parts), person, gen, source),
            )
            if not rows.rowcount:
                return False
            c.execute(
                "UPDATE people SET calls=calls+?,tokens=tokens+? WHERE id=?",
                (prior_calls + int(is_model), tokens, person),
            )
            return True

    def receipt(self, person, gen, source, index, part):
        """Only consecutive accepted parts can finalize a turn. No inference of human delivery."""
        with self.tx() as c:
            if not self.current(person, gen):
                return False
            row = c.execute(
                """SELECT * FROM inbox WHERE person=? AND generation=? AND source=?
                             AND state='sending'""",
                (person, gen, source),
            ).fetchone()
            if not row or index != row["delivered"] or index >= row["pieces"]:
                return False
            bundle = self.vault.open(person + source, row["data"])
            if bundle["parts"][index] != part:
                return False
            done = index + 1 == row["pieces"]
            c.execute(
                """UPDATE inbox SET delivered=?,state=?,data=? WHERE person=? AND source=?""",
                (
                    index + 1,
                    "accepted" if done else "sending",
                    None if done else row["data"],
                    person,
                    source,
                ),
            )
            if done:
                r, d = self._read(c, person)
                if d["cfg"]["remember"] and bundle["text"]:
                    d["turns"] = (d["turns"] + [[bundle["text"][:1500], bundle["answer"][:1800]]])[
                        -6:
                    ]
                    self._write(c, person, d)
                c.execute(
                    """UPDATE people SET state='online',accepted=accepted+1,updated=? WHERE id=?""",
                    (int(self.clock()), person),
                )
            return True

    def memory_command(self, person, gen, text):
        """Explicit member commands are handled locally, without an LLM."""
        add = text.startswith(("记住：", "记住:"))
        if not add and text not in ("查看记忆", "清空记忆", "清空上下文"):
            return None
        with self.tx() as c:
            if not self.current(person, gen):
                raise Problem("已经暂停。")
            _, d = self._read(c, person)
            note = d["cfg"]["memory"]
            if text == "查看记忆":
                return note or "目前没有长期记忆。"
            if add:
                try:
                    extra = clean(text[3:], 1000, multiline=True)
                except Problem:
                    return "这条记忆太长或含有特殊字符，请缩短后再试。"
                if not extra:
                    return "可以发「记住：」再加上想保留的内容。"
                if extra not in note.splitlines():
                    note = (note + "\n" + extra).strip()
                if len(note) > 4000:
                    return "记忆已满，请先整理旧内容。"
                reply = "记好了。发「查看记忆」可以核对。"
            elif text == "清空上下文":
                reply = "已清空最近的对话上下文。"
            else:
                note = ""
                reply = "已清空我的本地长期记忆和最近的对话上下文。"
            d["cfg"]["memory"] = note
            d["turns"] = []
            self._write(c, person, d)
            c.execute("UPDATE people SET revision=revision+1 WHERE id=?", (person,))
            return reply
