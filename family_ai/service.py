"""Independent per-person workers. A new profile never starts polling by itself."""

import secrets
import threading
import time
from . import photos, public_search, auto_search
from .instance import Lease
from .providers import ModelClient, Failure, Problem, profile, make_body
from .budget import BudgetBook, HOST, identity
from .recovery import Recovery
from .pricing import estimate_size
from .wechat import WeChat, HOME, incoming, split_text, STOP_WORDS


class Pairing:
    def __init__(self, service):
        self.service = service
        self.lock = threading.RLock()
        self.flows = {}

    def start(self, person, rev):
        service = self.service
        if service.store.demo:
            raise Problem("演示模式只使用虚构账号。")
        row = service.store.detail(person)
        if row["bound"] or row["enabled"] or row["revision"] != rev:
            raise Problem("请刷新后检查该成员的绑定。")
        key = secrets.token_hex(12)
        with self.lock:
            self.flows[person] = dict(key=key, state="loading", time=time.monotonic())
        threading.Thread(target=self._run, args=(person, rev, key), daemon=True).start()
        return dict(key=key)

    def status(self, person, key):
        with self.lock:
            active = self.flows.get(person)
            if not active or key != active["key"]:
                raise Problem("本次绑定已结束。")
            return dict(active)

    def cancel(self, person, key=None):
        with self.lock:
            if person in self.flows and (key is None or self.flows[person]["key"] == key):
                self.flows.pop(person, None)

    def _run(self, person, rev, key):
        def update(state, matrix=None):
            with self.lock:
                if self.service.closed.is_set():
                    return False
                item = self.flows.get(person)
                if not item or item["key"] != key:
                    return False
                item["state"] = state
                if matrix:
                    item["matrix"] = matrix
                if state not in ("waiting", "confirming"):
                    item.pop("matrix", None)
                return True

        try:
            token, matrix = self.service.wx.code()
            base = HOME
            until = time.monotonic() + 238
            if not update("waiting", matrix):
                return
            while time.monotonic() < until and not self.service.closed.wait(1):
                with self.lock:
                    if self.flows.get(person, {}).get("key") != key:
                        return
                state, data = self.service.wx.scan(base, token)
                if state == "confirmed":
                    with self.lock:
                        if (
                            self.flows.get(person, {}).get("key") != key
                            or self.service.closed.is_set()
                            or time.monotonic() >= until
                        ):
                            update("expired")
                            return
                        self.service.store.bind(person, rev, data)
                        update("confirmed")
                    return
                if state == "expired" or not update(state):
                    break
                base = data
            update("expired")
        except Exception as exc:
            with self.lock:
                if update("error"):
                    self.flows[person]["message"] = (
                        str(exc) if isinstance(exc, Problem) else "微信绑定没有完成，请重试。"
                    )


class FamilyService:
    def __init__(
        self, store, *, wx=None, model=None, download=photos.fetch_photo, host=None, host_cfg=None
    ):
        self.store = store
        self.wx = wx or WeChat()
        self.model = model or ModelClient()
        self.download = download
        self.host = host
        self.host_cfg = host_cfg
        self.budgets = BudgetBook(store)
        self.recovery = Recovery(self.budgets, self.model)
        self.host_token = None
        self.host_checked = None
        self.check_thread = None
        self._store_closed = False
        self.photos = photos.available()
        self.closed = threading.Event()
        self.pair = Pairing(self)
        self.guard = threading.RLock()
        self.workers = {}
        self.lookup = set()
        self.by_notice = set()
        self.auto = False

    def begin(self):
        self.auto = True
        self._sync()
        with self.guard:
            if not self.closed.is_set() and not self.store.demo and self.check_thread is None:
                self.check_thread = threading.Thread(
                    target=self._watch_recovery, daemon=True, name="api-recovery"
                )
                self.check_thread.start()

    def _close_if_idle(self):
        with self.guard:
            if (
                self.closed.is_set()
                and not self.workers
                and self.check_thread is None
                and not self._store_closed
            ):
                self.store.close()
                self._store_closed = True

    def _watch_recovery(self):
        try:
            # A single worker per manager. Missed checks during sleep never form a queue.
            while not self.closed.wait(15):
                try:
                    self.check_recovery()
                except Exception:
                    # No raw service exceptions or personal details belong in the UI.
                    continue
        finally:
            with self.guard:
                self.check_thread = None
                self._close_if_idle()

    def check_recovery(self):
        if self.store.demo or self.closed.is_set():
            return
        people = self.store.active()
        if self.host_token is not None and self.host_cfg is not None:
            people.insert(0, (HOST, None))
        for owner, generation in people:
            if self.closed.is_set():
                return
            try:
                if self.recovery.due(owner):
                    self._check_one(owner, generation)
            except Exception:
                continue

    def _check_one(self, owner, generation):
        expected = self.host_token() if owner == HOST else generation
        if expected is None:
            return

        def active():
            if self.closed.is_set():
                return False
            try:
                if owner == HOST:
                    return self.host_token() == expected
                return self.store.current(owner, expected)
            except Exception:
                return False

        if active():
            cfg = self._cfg(owner)
            self.recovery.run(owner, cfg, active, self.host_checked if owner == HOST else None)

    def _sync(self):
        if not self.auto or self.closed.is_set() or self.store.demo:
            return
        with self.guard:
            for person, gen in self.store.active():
                if person in self.workers:
                    continue
                worker = threading.Thread(target=self._run, args=(person, gen), daemon=True)
                self.workers[person] = worker
                worker.start()

    def close(self):
        self.closed.set()
        # Long polls may still be unwinding. They are unable to commit or send.
        with self.pair.lock:
            self.pair.flows.clear()
        self._close_if_idle()

    def valid(self, person, gen):
        return not self.closed.is_set() and self.store.current(person, gen)

    def _run(self, person, gen):
        ticket = None
        try:
            initial = self.store.runtime(person, gen)
            if not initial:
                return
            try:
                ticket = Lease("bot:" + initial["binding"]["bot"])
            except Problem:
                self.store.mark(person, gen, "session", stop=True)
                return
            delay = 1
            while self.valid(person, gen):
                try:
                    self.cycle(person, gen)
                    delay = 1
                    self.closed.wait(0.35)
                except Exception as exc:
                    if not self.valid(person, gen):
                        return
                    if isinstance(exc, Failure) and exc.code == "auth":
                        self.store.mark(person, gen, "session", stop=True)
                        return
                    self.store.mark(person, gen, "offline")
                    self.closed.wait(delay)
                    delay = min(delay * 2, 30)
        finally:
            if ticket:
                ticket.close()
            with self.guard:
                self.workers.pop(person, None)
            if not self.closed.is_set():
                self._sync()
            else:
                self._close_if_idle()

    def cycle(self, person, gen):
        if not self.valid(person, gen):
            return
        self.drain(person, gen)
        d = self.store.runtime(person, gen)
        if not d or not self.valid(person, gen):
            return
        b = d["binding"]
        if self.store.reserved(b["bot"], b["peer"]):
            self.store.mark(person, gen, "session", stop=True)
            return
        cursor, raw = self.wx.poll(b, d["cursor"])
        if not self.valid(person, gen):
            return
        batch = []
        for m in raw:
            event = incoming(m, b, d["cfg"])
            if event:
                batch.append(event)
        self.store.ingest(person, gen, cursor, batch)
        self.store.mark(person, gen, "online")
        self.drain(person, gen)

    def drain(self, person, gen):
        while self.valid(person, gen):
            turn = self.store.take(person, gen)
            if not turn:
                break
            source, event, d = turn
            try:
                self._reply(person, gen, source, event, d)
            except Exception as exc:
                if not self.valid(person, gen):
                    return
                code = exc.code if isinstance(exc, Failure) else "failure"
                self.store.abandon(person, gen, source, code)
                if code in ("quota", "auth", "invalid"):
                    self.store.mark(person, gen, code, stop=True)
                    break

    def _reply(self, person, gen, source, event, d):
        cfg = d["cfg"]
        b = d["binding"]
        if not self.valid(person, gen):
            return
        if b["peer"] != event["peer"] or b["bot"] != event["bot"]:
            raise Failure("invalid")
        text = event["text"]
        if text in STOP_WORDS:
            self.store.mark(person, gen, "revoked", stop=True)
            return
        photo = None
        if event.get("image"):
            if not cfg["images"] or not self.photos:
                raise Failure("unsupported")
            try:
                photo = self.download(event["image"])
            except Exception:
                self.store.abandon(person, gen, source, "media")
                return
        if not self.valid(person, gen):
            return
        local = None
        if not photo:
            if event.get("typed", True):
                local = self.store.memory_command(person, gen, text)
            elif text.startswith(("记住：", "记住:")) or text in (
                "清空记忆",
                "清空上下文",
                "查看记忆",
            ):
                local = "为了避免听错，请把这条记忆指令用文字再发一次。"
        prior_calls = prior_tokens = 0
        if local is not None:
            text, answer, tokens = "", local, 0
        else:
            text = text or "请帮我看一下这张图片。"
            size = estimate_size(make_body(cfg, text, d["turns"], photo)[1])

            lookup = None
            autonomous = False
            looked_up = False
            if (
                cfg.get("web")
                and public_search.supported(cfg)
                and not photo
                and event.get("single_public_input")
                and auto_search.allowed(text)
            ):
                history = [t[0] for t in d["turns"][-2:]] if cfg["remember"] else []
                lookup = public_search.recent_question(text, history)
                autonomous = cfg.get("webAuto", False)

            def generate(selected):
                nonlocal looked_up
                looked_up = False
                if lookup and selected.get("web") and public_search.supported(selected):
                    looked_up = True
                    answer, used = self.model.search(selected, lookup)
                    return answer or public_search.no_results(
                        lookup, not used.raw.get("web_search_calls")
                    ), used
                if (
                    not lookup
                    and autonomous
                    and selected.get("web")
                    and selected.get("webAuto")
                    and public_search.supported(selected)
                ):
                    return self.model.decide(selected, text, d["turns"])
                return self.model.generate(selected, text, d["turns"], photo)

            try:
                answer, tokens = self.budgets.answer(
                    person, cfg, size, generate, lambda: self.valid(person, gen), photo=bool(photo)
                )
                if isinstance(answer, public_search.Query):
                    # Re-check member, budget and fallback before spending on a search.
                    lookup = answer
                    prior_calls, prior_tokens = 1, int(tokens)
                    answer, tokens = self.budgets.answer(
                        person, cfg, size, generate, lambda: self.valid(person, gen), output=1700
                    )
            except Failure as exc:
                if not looked_up or exc.code not in {
                    "offline",
                    "rate",
                    "busy",
                    "invalid",
                    "format",
                }:
                    raise
                answer, tokens = public_search.no_results(lookup, True), 0
                local = answer
        if not self.valid(person, gen):
            return
        parts = split_text(answer)
        if not self.store.plan(
            person,
            gen,
            source,
            text,
            answer,
            parts,
            prior_tokens + int(tokens),
            is_model=local is None,
            prior_calls=prior_calls,
        ):
            return
        for index, part in enumerate(parts):
            if not self.valid(person, gen):
                return
            try:
                status = self.wx.send(b, event["context"], source, index, part)
                if status == "accepted":
                    if self.store.receipt(person, gen, source, index, part):
                        continue
                    status = "uncertain"
            except Exception:
                status = "uncertain"
            self.store.abandon(
                person, gen, source, "rejected" if status == "rejected" else "uncertain"
            )
            break

    def models(self, person, rev, connection=None):
        if self.store.demo:
            return ["demo-light", "demo-plus"]
        with self.guard:
            if person in self.lookup or len(self.lookup) >= 3:
                raise Problem("正在获取可用模型，请稍等。")
            self.lookup.add(person)
        try:
            old = self.store.config(person, rev) if person else {}
            if connection is not None:
                if not isinstance(connection, dict):
                    raise Problem("请填入完整连接。")
                fields = {
                    k: connection[k]
                    for k in ("provider", "base", "secret", "forgetKey")
                    if k in connection
                }
                data = profile({"name": "连接验证", **fields}, old, self.store.sponsor)
            else:
                data = old
            if not data.get("base") or not (
                data.get("secret") or data.get("provider") in ("local", "sponsor")
            ):
                raise Problem("请先填写该 API 的地址或密钥。")
            values = self.model.models(data)
            if person:
                self.store.config(person, rev)
            return values
        finally:
            with self.guard:
                self.lookup.discard(person)

    def _cfg(self, owner):
        if owner == HOST:
            if not self.host_cfg:
                raise Problem("原有助手暂时不可用。")
            return self.host_cfg()
        return self.store.config(owner, None)

    def list_people(self):
        with self.store.lock:
            members = self.store.people()
            for member in members:
                member["budget"] = self.budgets.get(member["id"], self._cfg(member["id"]))
            primary = self.host() if self.host else None
            if primary and self.host_cfg:
                try:
                    primary["budget"] = self.budgets.get(HOST, self.host_cfg())
                except Exception:
                    primary["budget"] = None
        return dict(
            people=members,
            demo=self.store.demo,
            images=self.photos,
            sponsor=self.store.sponsor,
            host=primary,
        )

    def fee_alerts(self):
        """Generic tray signals only. No names, amounts or messages leave the manager."""
        if self.store.demo or self.closed.is_set():
            return 0, False
        state = self.list_people()
        people = state["people"] + ([state["host"]] if state["host"] else [])
        keys = set()
        pending = 0
        for item in people:
            status = item.get("budget")
            if (
                not status
                or not status["alert"]
                or not status["notifyEnabled"]
                or status["pending"]
            ):
                continue
            pending += 1
            identity_key = (item.get("id", HOST), status["month"])
            if status["capped"]:
                keys.add((*identity_key, "cap"))
            elif status["warning"]:
                keys.add((*identity_key, "warn"))
            if status["reason"]:
                keys.add((*identity_key, status["reason"]))
            if status["unknown"]:
                keys.add((*identity_key, "uncertain"))
        with self.guard:
            changed = bool(keys - self.by_notice)
            self.by_notice.update(keys)
            self.by_notice = {key for key in self.by_notice if key[1] == self.budgets.month()}
        return pending, changed

    def _budget_command(self, op, person, req):
        if not person:
            raise Problem("请先保存这位家人。")
        with self.store.lock:
            cfg = self._cfg(person)
            if op == "budget":
                return self.budgets.get(person, cfg, detail=True)
            if op != "backupModels":
                return self.budgets.change(person, cfg, req)
            if req.get("identity") != identity(cfg):
                raise Problem("模型设置已更新，重新打开后再试。")
            old = self.budgets.old_backup(person, cfg, req.get("revision"))
            if self.store.demo:
                return dict(models=["demo-light", "demo-plus"])
            connection = req.get("connection")
            if not isinstance(connection, dict):
                raise Problem("请选择备用连接。")
            if connection.get("provider") == "same":
                target = cfg
            else:
                fields = {
                    k: connection[k]
                    for k in ("provider", "base", "secret", "forgetKey")
                    if k in connection
                }
                target = profile({"name": "验证", **fields}, old, self.store.sponsor)
            if not target.get("base") or not (
                target.get("secret") or target["provider"] in ("sponsor", "local")
            ):
                raise Problem("请填写备用接口和密钥。")
        with self.guard:
            if person in self.lookup or len(self.lookup) >= 3:
                raise Problem("正在获取可用模型，请稍等。")
            self.lookup.add(person)
        try:
            values = self.model.models(target)
            self.budgets.old_backup(person, cfg, req.get("revision"))
            return dict(models=values)
        finally:
            with self.guard:
                self.lookup.discard(person)

    def execute(self, req):
        """Use the same strict, allow-listed RPC in the native and standalone clients."""
        if self.closed.is_set() or not isinstance(req, dict):
            raise Problem("管理页已关闭，请重新打开。")
        op = req.get("action")
        person = req.get("id", "")
        rev = req.get("revision", 0)
        if not isinstance(person, str) or type(rev) is not int:
            raise Problem("请重新打开设置。")
        if op == "list":
            return self.list_people()
        if op in ("budget", "saveBudget", "reconcile", "resetRoute", "backupModels"):
            return self._budget_command(op, person, req)
        if op == "hostRead" or op == "hostSave":
            if not self.host:
                raise Problem("原有助手没有接入。")
            if op == "hostRead":
                return self.store.host_memory("default")
            if req.get("memory") and req.get("memoryOK") is not True:
                raise Problem("请确认本人同意保存。")
            if not isinstance(req.get("memory"), str):
                raise Problem("请输入记忆。")
            return self.store.host_memory("default", req["memory"], rev)
        if op == "get":
            with self.store.lock:
                info = self.store.detail(person)
                info["budget"] = self.budgets.get(person, self._cfg(person))
                return info
        if op == "save":
            data = req.get("settings")
            if not isinstance(data, dict) or (data.get("images") and not self.photos):
                raise Problem("设置不完整或尚未安装图片支持。")
            person = self.store.save(person, rev, data)
            self.pair.cancel(person)
            return self.execute(dict(action="get", id=person))
        if op == "models":
            return dict(models=self.models(person, rev, req.get("connection")))
        if op == "pair":
            if req.get("confirm") is not True:
                raise Problem("请先确认绑定对象。")
            if self.store.demo:
                self.store.bind(
                    person,
                    rev,
                    dict(bot="example-" + person, peer="demo-" + person, token="sample", base=HOME),
                )
                return dict(simulated=True)
            return self.pair.start(person, rev)
        if op == "pairStatus":
            return self.pair.status(person, req.get("key"))
        if op == "cancelPair":
            if not req.get("key"):
                raise Problem("请重新打开绑定页。")
            self.pair.cancel(person, req["key"])
            return {}
        if op in ("start", "pause", "unbind", "clear", "delete"):
            if op != "pause" and req.get("confirm") is not True:
                raise Problem("请确认本次操作。")
            self.store.manage(person, rev, op)
            self.pair.cancel(person)
            self._sync()
            return self.execute(dict(action="get", id=person)) if op != "delete" else {}
        raise Problem("当前版本不支持该操作。")

    def dispatch(self, req):
        try:
            return dict(ok=True, result=self.execute(req))
        except Problem as e:
            return dict(ok=False, message=str(e))
        except Exception:
            return dict(ok=False, message="暂时无法处理，请检查本机记录和连接。")
