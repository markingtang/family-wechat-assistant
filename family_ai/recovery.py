"""Opt-in recovery for the fixed OpenAI endpoint. No polling of chat or balance pages."""

from .budget import (
    CHECK_OUTPUT,
    HOST,
    NO_CHARGE,
    RETURN_MINUTES,
    identity,
    supports_return,
    threshold,
    totals,
)
from .pricing import resolve_rate, units
from .providers import Failure
import secrets


def eligible(data):
    period = data["policy"].get("returnMinutes")
    return bool(data["quota"] and type(period) is int and period and period in RETURN_MINUTES)


class Recovery:
    def __init__(self, book, client):
        self.book = book
        self.store = book.store
        self.client = client

    def due(self, owner):
        # The (encrypted) fees record is enough to skip ordinary online members.
        with self.store.lock:
            row = self.store.db.execute(
                "SELECT data FROM budgets WHERE person=?", (owner,)
            ).fetchone()
            if not row:
                return False
            data = self.store.vault.open("fees:" + owner, row[0])
            return eligible(data) and self.store.clock() >= data.get("returnState", {}).get(
                "next", 0
            )

    def _claim(self, owner, cfg, active):
        with self.store.tx() as db:
            if not active():
                return None
            data = self.book._read(db, owner, cfg)
            p, row = data["policy"], data["row"]
            state = data.setdefault("returnState", {})
            now = int(self.store.clock())
            if (
                not eligible(data)
                or now < state.get("next", 0)
                or row["pending"]
                or row.get("check")
                or not supports_return(cfg, p["backup"])
                or p["fingerprint"] != identity(cfg)
            ):
                return None
            period = p["returnMinutes"] * 60
            used, _ = totals(row)
            limit = units(p["limit"]) if p["limit"] else 0
            available = limit - used if limit else None
            line = threshold(p)
            rate = resolve_rate(cfg, p["primary"], p["currency"])
            reservation = rate.reserve(128, CHECK_OUTPUT, available) if rate else None
            if (p["early"] and line and used >= line) or (
                limit
                and (
                    row.get("unpriced", False) or not reservation or reservation[1] != CHECK_OUTPUT
                )
            ):
                state.update(next=now + period, result="budget")
                self.book._write(db, owner, data)
                return None
            key = secrets.token_hex(16)
            # Distinct from the chat reservation. A slow probe must never block local replies.
            row["check"] = dict(key=key, amount=reservation[0] if limit else 0, at=now)
            state.update(next=now + period)
            self.book._write(db, owner, data)
        return key, rate

    def _finish(self, owner, cfg, active, key, rate, code, usage, retry_after):
        with self.store.tx() as db:
            if (
                owner != HOST
                and not db.execute("SELECT 1 FROM people WHERE id=?", (owner,)).fetchone()
            ):
                return False
            data = self.book._read(db, owner, cfg)
            row, p = data["row"], data["policy"]
            check = row.get("check")
            if not check or check["key"] != key:
                return False
            row["check"] = None
            state = data["returnState"]
            now = int(self.store.clock())
            if code != "changed":
                row["checks"] = row.get("checks", 0) + 1
            if code not in NO_CHARGE or usage:
                row["charges"] += 1
                fee = rate.fee(usage) if rate else None
                if fee is None:
                    row["unknown"] += 1
                    row["held"] += check["amount"]
                    if not check["amount"]:
                        row["unpriced"] = True
                else:
                    row["spent"] += fee
                    row["primaryCost"] += fee
            if not code and not active():
                code = "changed"
            if not code:
                data["quota"] = False
                row.update(using=False, reason="")
                state.clear()
                state.update(last=now, result="restored", next=0)
            else:
                # Provider cooldowns take priority. Back off on ambiguous paid failures.
                delay = p["returnMinutes"] * 60
                if code in ("format", "offline", "auth", "invalid"):
                    delay = max(delay, 3600)
                state.update(
                    last=now,
                    result=code,
                    next=now + max(delay, retry_after),
                    retryAt=now + retry_after,
                )
            self.book._write(db, owner, data)
        return not code

    def run(self, owner, cfg, active, observed=None):
        # A successful foreground request must never race a second check for the same person.
        with self.store.lock:
            ticket = self._claim(owner, cfg, active)
            if ticket is None:
                return False
            key, rate = ticket
            self.book.live.add(key)
        try:
            code = "changed"
            usage = None
            wait = 0
            if active():
                try:
                    clean = {k: cfg[k] for k in ("provider", "base", "model", "secret") if k in cfg}
                    result = self.client.check_openai(clean, CHECK_OUTPUT)
                    usage = result.raw
                    code = ""
                except Failure as exc:
                    code, usage, wait = exc.code, exc.usage, exc.retry_after
                except Exception:
                    code = "offline"
            restored = self._finish(owner, cfg, active, key, rate, code, usage, wait)
        finally:
            with self.store.lock:
                self.book.live.discard(key)
        if observed and (usage or restored):
            observed(cfg["model"], usage, restored)
        return restored
