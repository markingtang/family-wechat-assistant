"""Private per-member spending policy, fixed-point ledger and one-hop failover.

No prompt, message body or recipient is copied to the billing table. A reservation
survives process exit. Uncertain requests never automatically release money or
move to a second provider. All dates use the Windows host's local calendar.
"""

from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import secrets
from .pricing import (
    AS_OF,
    TARIFFS,
    decimal_field,
    default_currency,
    money,
    pricing,
    resolve_rate,
    units,
    audio_fee,
)
from .providers import Failure, Problem, choices, profile, ready, valid_model, PRESETS

HOST = "@host"
LOCAL_REPLY = object()
RETURN_MINUTES = (0, 15, 30, 60, 180, 360)
CHECK_OUTPUT = 128
NO_CHARGE = {"auth", "quota", "rate", "busy", "invalid", "unsupported", "changed"}
REASONS = {
    "quota": "主 API 额度不足",
    "threshold": "已到费用提醒线",
    "budget": "主模型预算不足",
    "rate": "主模型短时限流",
    "busy": "主模型繁忙",
    "cap": "已达本月预算",
    "small": "剩余预算不足以完成本次请求",
    "missing": "需要核对模型单价",
    "review": "连接已变更，请重新核对费用设置",
    "backupQuota": "备用 API 额度也不足",
    "backupFail": "备用模型不可用",
    "uncertain": "有费用待核对",
    "photo": "备用模型未开启图片",
    "primaryFail": "主 API 额度不足，未启用备用",
}


def identity(cfg):
    payload = [cfg.get(k, "") for k in ("provider", "base", "model")]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()


def supports_return(cfg, backup):
    return bool(
        cfg.get("provider") in ("sponsor", "openai")
        and cfg.get("base") == PRESETS["openai"][1]
        and backup
        and backup["connection"]["provider"] == "local"
    )


def schedule_return(data, now, minimum=0, *, reset=False):
    period = data["policy"].get("returnMinutes", 0)
    if not period or not data["quota"]:
        data.pop("returnState", None)
        return
    state = data.setdefault("returnState", {})
    if reset or not state.get("next"):
        state.update(
            next=max(int(now) + period * 60, state.get("retryAt", 0)), result="waiting", last=0
        )
    if minimum:
        state["retryAt"] = max(state.get("retryAt", 0), int(now) + minimum)
        state["next"] = max(state["next"], state["retryAt"])


def initial(cfg):
    return dict(
        currency=default_currency(cfg),
        limit="",
        percent=80,
        notify="",
        warn=True,
        primary={"mode": "auto"},
        backup=None,
        early=False,
        busy=False,
        returnMinutes=0,
        fingerprint=identity(cfg),
    )


def backup_config(raw, primary, old, sponsor):
    if not isinstance(raw, dict):
        raise Problem("请填写备用连接。")
    if raw.get("provider") == "same":
        effort = raw.get("effort", "auto")
        name = raw.get("model", "")
        if not valid_model(name) or effort not in choices(primary["provider"], name):
            raise Problem("请检查备用模型和强度。")
        if name == primary["model"]:
            raise Problem("同一连接请选择不同的备用模型。")
        return dict(provider="same", model=name, effort=effort)
    fields = {
        k: raw[k]
        for k in ("provider", "base", "model", "effort", "secret", "forgetKey")
        if k in raw
    }
    out = profile({"name": "备用连接", **fields}, old or {}, sponsor)
    if not ready(out):
        raise Problem("请补全备用模型、接口与密钥。")
    if (
        out["base"] == primary["base"]
        and out["model"] == primary["model"]
        and out["secret"] == primary.get("secret", "")
    ):
        raise Problem("请使用另一个模型或独立的备用连接。")
    return {k: out[k] for k in ("provider", "base", "secret", "model", "effort")}


def route_config(primary, backup):
    alt = {**primary}
    alt.pop("web", None)
    alt.pop("webAuto", None)
    other = backup["connection"]
    if other["provider"] == "same":
        alt.update(model=other["model"], effort=other["effort"])
    else:
        alt.pop("_protocol", None)
        alt.pop("_vision", None)
        # All endpoint-bound fields must be replaced together. Never inherit another key.
        alt.update({k: other[k] for k in ("provider", "base", "secret", "model", "effort")})
    return alt


def validate_policy(raw, cfg, old, sponsor, demo):
    if not isinstance(raw, dict):
        raise Problem("请填写预算设置。")
    x = initial(cfg)
    currency = raw.get("currency", x["currency"])
    pct = raw.get("percent", 80)
    if currency not in ("USD", "CNY") or type(pct) is not int or not 1 <= pct <= 100:
        raise Problem("请选择币种，提醒比例应为 1 到 100 的整数。")
    if not isinstance(raw.get("limit", ""), str):
        raise Problem("请选择不限制或填写月预算。")
    for flag in ("warn", "early", "busy"):
        if flag in raw and type(raw[flag]) is not bool:
            raise Problem("请检查预警和切换选项。")
    x.update(
        currency=currency,
        limit=decimal_field(raw.get("limit", ""), blank=True),
        percent=pct,
        warn=raw.get("warn", True),
        primary=pricing(raw.get("primary", {}), cfg),
    )
    if not x["limit"] and x["warn"]:
        x["notify"] = decimal_field(raw.get("notify", ""), blank=True)
    measured = bool(x["limit"] or x["notify"])
    if measured and not resolve_rate(cfg, x["primary"], currency):
        raise Problem("当前主模型没有相同币种的参考价，请填主模型单价。")
    backup = raw.get("backup")
    period = raw.get("returnMinutes", 0)
    if type(period) is not int or period not in RETURN_MINUTES or (period and not backup):
        raise Problem("请选择自动切回的检查间隔。")
    if backup is not None:
        if not isinstance(backup, dict) or raw.get("consent") is not True:
            raise Problem("请确认这位家人同意使用备用连接和相同的记忆。")
        prev = (old.get("backup") or {}).get("connection", {})
        con = backup_config(backup.get("connection"), cfg, prev, sponsor)
        if demo and (con.get("secret") or con.get("provider") not in ("local", "same")):
            raise Problem("演示仅使用虚构的本机模型。")
        alt = route_config(cfg, {"connection": con})
        rate = pricing(backup.get("rate", {}), alt)
        if measured and not resolve_rate(alt, rate, currency):
            raise Problem("请填写备用模型单价，或确认本机模型免费。")
        x["backup"] = dict(connection=con, rate=rate, vision=backup.get("vision") is True)
        if period and not supports_return(cfg, x["backup"]):
            raise Problem("自动切回需要使用 OpenAI 主连接和本机备用模型。")
        x["returnMinutes"] = period
        x["early"] = raw.get("early", False) and measured and x["warn"]
        x["busy"] = raw.get("busy", False)
    return x


def public_policy(policy):
    visible = {
        k: policy[k]
        for k in ("currency", "limit", "percent", "notify", "warn", "primary", "early", "busy")
    }
    visible["returnMinutes"] = policy.get("returnMinutes", 0)
    b = policy["backup"]
    if b:
        c = b["connection"]
        visible["backup"] = {
            "vision": b["vision"],
            "rate": b["rate"],
            "connection": {
                **{k: c[k] for k in ("provider", "model", "base", "effort") if k in c},
                "hasKey": bool(c.get("secret")),
            },
        }
    else:
        visible["backup"] = None
    return visible


def fresh(month):
    return dict(
        month=month,
        spent=0,
        unknown=0,
        unpriced=False,
        held=0,
        charges=0,
        primaryCost=0,
        backupCost=0,
        reason="",
        using=False,
        adjusted=False,
        pending=None,
    )


def threshold(policy):
    if not policy["warn"]:
        return 0
    if policy["limit"]:
        return (units(policy["limit"]) * policy["percent"] + 99) // 100
    return units(policy["notify"]) if policy["notify"] else 0


def totals(row):
    wait = (
        row["held"]
        + (row["pending"] or {}).get("amount", 0)
        + (row.get("check") or {}).get("amount", 0)
    )
    return row["spent"] + wait, wait


def report(data, cfg):
    pol, row = data["policy"], data["row"]
    amount, reserved = totals(row)
    line = threshold(pol)
    ceiling = units(pol["limit"]) if pol["limit"] else 0
    confirmed = row["spent"] + row["held"]
    capped = bool(ceiling and confirmed >= ceiling)
    warning = bool(line and confirmed >= line)
    mismatch = pol["fingerprint"] != identity(cfg)
    review = mismatch and (bool(pol["backup"]) or pol["primary"]["mode"] != "auto")
    reason = row["reason"]
    if review:
        reason = "review"
    using = bool(
        pol["backup"]
        and not review
        and reason not in ("backupFail", "backupQuota", "photo", "cap", "small", "missing")
        and (row["using"] or data["quota"])
    )
    backup = (pol["backup"] or {}).get("connection", {})
    if data["quota"] and not reason:
        reason = "quota" if backup else "primaryFail"
    severity = (
        "block"
        if (
            reason
            in (
                "primaryFail",
                "backupFail",
                "backupQuota",
                "missing",
                "review",
                "small",
                "photo",
                "cap",
            )
            or (capped and not using)
        )
        else "warn"
        if (warning or capped or row["unknown"] or using or reason)
        else ""
    )
    state = data.get("returnState", {})
    return dict(
        recovery=dict(
            minutes=pol.get("returnMinutes", 0),
            next=state.get("next", 0),
            last=state.get("last", 0),
            result=state.get("result", ""),
            checking=bool(row.get("check")),
            checks=row.get("checks", 0),
        ),
        currency=pol["currency"],
        month=row["month"],
        limit=pol["limit"],
        spent=money(row["spent"]),
        reserved=money(reserved),
        unknown=row["unknown"],
        remaining=money(max(0, ceiling - amount)) if ceiling else "",
        primaryCost=money(row["primaryCost"]),
        backupCost=money(row["backupCost"]),
        calls=row["charges"],
        threshold=money(line) if line else "",
        warning=warning,
        capped=capped,
        alert=severity,
        notifyEnabled=pol["warn"],
        adjusted=row["adjusted"],
        pending=bool(row["pending"] or row.get("check")),
        reason=reason,
        message=REASONS.get(reason, ""),
        active=using,
        backupModel=backup.get("model", ""),
        exhausted=data["quota"],
        review=review,
        revision=data["revision"],
        stamp=data["stamp"],
    )


@dataclass
class Ticket:
    owner: str
    key: str
    month: str
    cfg: dict
    rate: object
    backup: bool
    reason: str
    revision: int


class BudgetBook:
    """The caller owns authentication and member lookup. All writes share the store lock."""

    def __init__(self, store):
        self.store = store
        self.live = set()

    def month(self):
        return datetime.fromtimestamp(self.store.clock()).strftime("%Y-%m")

    def _read(self, c, owner, cfg):
        if owner != HOST and not c.execute("SELECT 1 FROM people WHERE id=?", (owner,)).fetchone():
            raise Problem("已删除该家人。")
        blob = c.execute("SELECT data FROM budgets WHERE person=?", (owner,)).fetchone()
        now = self.month()
        if not blob:
            return dict(policy=initial(cfg), revision=0, stamp=0, quota=False, row=fresh(now))
        data = self.store.vault.open("fees:" + owner, blob[0])
        row = data["row"]
        pending = row["pending"]
        if pending and pending["key"] not in self.live:
            # Interrupted calls stay reserved pending manual reconciliation.
            row.update(
                pending=None,
                unknown=row["unknown"] + 1,
                unpriced=row.get("unpriced", False) or not pending["amount"],
                held=row["held"] + pending["amount"],
                reason="uncertain",
            )
        check = row.get("check")
        if check and check["key"] not in self.live:
            # A crash never rolls back the cooldown or silently releases a reservation.
            row.update(
                check=None,
                unknown=row["unknown"] + 1,
                held=row["held"] + check["amount"],
                unpriced=row.get("unpriced", False) or not check["amount"],
            )
            data.setdefault("returnState", {}).update(result="interrupted", last=check["at"])
        if row["month"] != now and not row["pending"] and not row.get("check"):
            data["previous"] = row
            data["row"] = fresh(now)
        return data

    def _write(self, c, owner, data):
        data["stamp"] += 1
        sealed = self.store.vault.seal("fees:" + owner, data)
        c.execute("INSERT OR REPLACE INTO budgets VALUES(?,?)", (owner, sealed))

    def get(self, owner, cfg, *, detail=False):
        with self.store.lock:
            d = self._read(self.store.db, owner, cfg)
            result = report(d, cfg)
            if detail:
                result.update(
                    policy=public_policy(d["policy"]),
                    primaryProvider=cfg["provider"],
                    primaryModel=cfg["model"],
                    tariffs=TARIFFS,
                    asOf=AS_OF,
                    identity=identity(cfg),
                )
            return result

    def old_backup(self, owner, cfg, rev):
        with self.store.lock:
            data = self._read(self.store.db, owner, cfg)
            if rev != data["revision"]:
                raise Problem("预算设置已更改，请重新打开。")
            return (data["policy"].get("backup") or {}).get("connection", {})

    def change(self, owner, cfg, req):
        with self.store.tx() as c:
            data = self._read(c, owner, cfg)
            p, r = data["policy"], data["row"]
            rev = req.get("revision")
            if (
                type(rev) is not int
                or rev != data["revision"]
                or req.get("identity") != identity(cfg)
            ):
                raise Problem("模型或费用设置已变化，请重新打开后核对。")
            if r["pending"] or r.get("check"):
                raise Problem("有消息或可用性检查正在处理，请稍后保存。")
            action = req.get("action")
            if action == "saveBudget":
                new = validate_policy(
                    req.get("policy"), cfg, p, self.store.sponsor, self.store.demo
                )
                if new["currency"] != p["currency"] and (r["spent"] or r["unknown"] or r["held"]):
                    raise Problem("本月已记账，请在同一种币种下填写两组单价。新月份可更换币种。")
                if (new["limit"] or new["notify"]) and r.get(
                    "unpriced", r["unknown"] and not r["held"]
                ):
                    raise Problem("有未计价用量，请先校准本月已用金额。")
                if p["fingerprint"] != new["fingerprint"] or not new["backup"]:
                    data["quota"] = False
                data["policy"] = new
                schedule_return(
                    data, self.store.clock(), reset=p.get("returnMinutes") != new["returnMinutes"]
                )
                r.update(reason="", using=False)
            elif action == "resetRoute" and req.get("confirm") is True:
                data["quota"] = False
                data.pop("returnState", None)
                r.update(reason="", using=False)
            elif action == "reconcile" and req.get("confirm") is True:
                if req.get("stamp") != data["stamp"] or req.get("month") != r["month"]:
                    raise Problem("本月用量已更新，请重新打开后核对。")
                value = units(decimal_field(req.get("amount"), 6, zero=True))
                r.update(
                    spent=value,
                    held=0,
                    unknown=0,
                    unpriced=False,
                    adjusted=True,
                    reason="",
                    using=False,
                )
            else:
                raise Problem("请核对本次操作。")
            data["revision"] += 1
            self._write(c, owner, data)
        return self.get(owner, cfg, detail=True)

    def _reserve(self, owner, cfg, size, output, photo, force, revision, guard):
        issue = None
        ticket = None
        with self.store.tx() as c:
            if not guard():
                raise Failure("changed")
            data = self._read(c, owner, cfg)
            p, r = data["policy"], data["row"]
            if revision is not None and revision != data["revision"]:
                raise Failure("changed")
            if r["pending"]:
                raise Failure("busy_budget")
            line = threshold(p)
            used, _ = totals(r)
            ceiling = units(p["limit"]) if p["limit"] else 0
            available = max(ceiling - used, 0) if ceiling else None
            mismatch = p["fingerprint"] != identity(cfg)
            special = bool(p["backup"]) or p["primary"]["mode"] != "auto"
            preferred = force or ("quota" if data["quota"] and p["backup"] else "")
            if (
                not preferred
                and p["early"]
                and line
                and used >= line
                and not (photo and not p["backup"]["vision"])
            ):
                preferred = "threshold"
            candidates = [True] if preferred else [False, True] if p["backup"] else [False]
            reason = preferred
            if mismatch and special:
                issue = "review"
                candidates = []
            elif ceiling and r.get("unpriced", r["unknown"] and not r["held"]):
                issue = "uncertain"
                candidates = [True] if p["backup"] and p["backup"]["rate"]["mode"] == "free" else []
                if candidates:
                    reason = "budget"
            for second in candidates:
                if second:
                    if not p["backup"]:
                        issue = "primaryFail"
                        break
                    if photo and not p["backup"]["vision"]:
                        issue = "photo"
                        break
                    selected = route_config(cfg, p["backup"])
                    spec = p["backup"]["rate"]
                else:
                    selected = {**cfg}
                    spec = p["primary"]
                # A returned search context is not reliably bounded by a token cap.
                # Do not opt into any web charges under a capped or custom-priced plan.
                if ceiling or p["currency"] != "USD" or spec["mode"] != "auto":
                    selected.pop("web", None)
                rate = resolve_rate(selected, spec, p["currency"])
                if rate is None:
                    pre = (0, None) if not ceiling and not p["notify"] else None
                    blocked = "missing"
                else:
                    pre = rate.reserve(size, output, available)
                    blocked = "cap" if ceiling and used >= ceiling else "small"
                if pre is None:
                    issue = blocked
                    reason = "budget"
                    continue
                amount, maximum = pre
                key = secrets.token_hex(12)
                if maximum:
                    selected["_limit"] = maximum
                r["pending"] = dict(key=key, amount=amount if ceiling else 0)
                ticket = Ticket(
                    owner, key, r["month"], selected, rate, second, reason, data["revision"]
                )
                break
            if not ticket:
                r.update(reason=issue or "small", using=False)
            self._write(c, owner, data)
            if ticket:
                self.live.add(ticket.key)
        if not ticket:
            raise Failure("budget")
        return ticket

    def _settle(self, ticket, usage, code, retry_after=0):
        try:
            with self.store.tx() as c:
                if (
                    ticket.owner != HOST
                    and not c.execute("SELECT 1 FROM people WHERE id=?", (ticket.owner,)).fetchone()
                ):
                    return False
                data = self._read(c, ticket.owner, ticket.cfg)
                pol, row = data["policy"], data["row"]
                pending = row["pending"]
                if not pending or pending["key"] != ticket.key or row["month"] != ticket.month:
                    return False
                row["pending"] = None
                row["using"] = ticket.backup
                row["reason"] = ticket.reason if ticket.backup else ""
                if (code not in NO_CHARGE or usage) and not (
                    ticket.cfg["provider"] == "local" and usage is LOCAL_REPLY
                ):
                    row["charges"] += 1
                    fee = ticket.rate.fee(usage) if ticket.rate else None
                    if fee is None:
                        row["unknown"] += 1
                        row["held"] += pending["amount"]
                        if not pending["amount"]:
                            row["unpriced"] = True
                        row["reason"] = "uncertain"
                    else:
                        row["spent"] += fee
                        row["backupCost" if ticket.backup else "primaryCost"] += fee
                if code == "quota":
                    if ticket.backup:
                        row.update(reason="backupQuota", using=False)
                    else:
                        data["quota"] = bool(pol["backup"])
                        row["reason"] = "quota" if pol["backup"] else "primaryFail"
                elif code and ticket.backup:
                    row.update(reason="backupFail", using=False)
                if code == "quota" and not ticket.backup:
                    schedule_return(data, self.store.clock(), retry_after, reset=True)
                # An already-issued local answer may finish after a successful check.
                if ticket.backup and ticket.reason == "quota" and not data["quota"]:
                    row.update(
                        using=False, reason="uncertain" if row["reason"] == "uncertain" else ""
                    )
                retry = bool(
                    not ticket.backup
                    and pol["backup"]
                    and not usage
                    and (code == "quota" or (pol["busy"] and code in ("busy", "rate")))
                )
                self._write(c, ticket.owner, data)
                return retry
        finally:
            with self.store.lock:
                self.live.discard(ticket.key)

    def answer(self, owner, cfg, size, generate, guard, *, output=2048, photo=False):
        """Choose before calling. Never use a second provider after ambiguous network errors."""
        force = ""
        revision = None
        for _ in range(2):
            ticket = self._reserve(owner, cfg, size, output, photo, force, revision, guard)
            try:
                if not guard():
                    raise Failure("changed")
                answer, count = generate(ticket.cfg)
            except BaseException as exc:
                code = exc.code if isinstance(exc, Failure) else "offline"
                if (
                    self._settle(
                        ticket, getattr(exc, "usage", None), code, getattr(exc, "retry_after", 0)
                    )
                    and guard()
                ):
                    force = code
                    revision = ticket.revision
                    continue
                raise
            usage = (
                LOCAL_REPLY
                if count is LOCAL_REPLY and ticket.cfg["provider"] == "local"
                else getattr(count, "raw", None)
            )
            self._settle(ticket, usage, "")
            if not guard():
                raise Failure("changed")
            return answer, count
        raise Failure("quota")

    def observe(self, owner, cfg, usage, *, audio=False):
        """Meter a host's unchanged default flow without modifying its request."""
        with self.store.tx() as c:
            data = self._read(c, owner, cfg)
            p, r = data["policy"], data["row"]
            if audio:
                fee = audio_fee(usage, p["currency"])
            else:
                rate = resolve_rate(cfg, p["primary"], p["currency"])
                fee = rate.fee(usage) if rate else None
            r["charges"] += 1
            if fee is None:
                r["unknown"] += 1
                r["unpriced"] = True
                r["reason"] = "uncertain"
            else:
                r["spent"] += fee
                r["primaryCost"] += fee
            self._write(c, owner, data)

    def host_flags(self, cfg):
        with self.store.lock:
            data = self._read(self.store.db, HOST, cfg)
            policy = data["policy"]
            return dict(
                controlled=bool(
                    policy["limit"]
                    or policy["backup"]
                    or policy["notify"]
                    or policy["primary"]["mode"] != "auto"
                ),
                limited=bool(policy["limit"]),
                fallback=bool(policy["backup"]),
                switched=bool(data["quota"] or data["row"]["using"]),
            )

    def notify_quota(self, cfg):
        with self.store.tx() as c:
            data = self._read(c, HOST, cfg)
            data["quota"] = bool(data["policy"]["backup"])
            data["row"]["reason"] = "quota" if data["quota"] else "primaryFail"
            schedule_return(data, self.store.clock())
            self._write(c, HOST, data)
