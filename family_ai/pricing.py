"""Local estimates only. Rates use millionths per million tokens, so no float rounding or FX."""

from dataclasses import dataclass
import json
import re

from .providers import Problem
from .public_search import COST_USD

UNIT = 1_000_000_000_000
PPM = 1_000_000
# Standard short-context and conservative peak prices. Source links in docs/budget.md.
AS_OF = "2026-12-31"
TARIFFS = {
    "openai": {
        "gpt-6.3-astra": ["USD", "8", "40", "0.40", "10"],
    },
    "deepseek": {
        "deepseek-flash": ["CNY", "2", "8", "0.04"],
        "deepseek-v4-flash": ["CNY", "2", "8", "0.04"],
        "deepseek-v4-flash-vision-exp": ["CNY", "2", "8", "0.04"],
        "deepseek-v4-pro": ["CNY", "9", "27", "0.30"],
    },
}


def decimal_field(value, places=2, *, blank=False, zero=False):
    if blank and value == "":
        return ""
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{1,8}(?:\.[0-9]{1," + str(places) + r"})?", value
    ):
        raise Problem(f"金额应为数字，最多保留 {places} 位小数。")
    main, _, frac = value.partition(".")
    result = (str(int(main)) + "." + frac.rstrip("0")).rstrip(".")
    if result == "0" and not zero:
        raise Problem("请输入大于零的金额，或选择不限制。")
    return result


def units(value, digits=12):
    whole, _, fraction = value.partition(".")
    return int(whole + fraction.ljust(digits, "0"))


def money(value):
    full, frac = divmod(value, UNIT)
    return (str(full) + "." + str(frac).zfill(12)).rstrip("0").rstrip(".")


def default_currency(cfg):
    return "CNY" if cfg.get("provider") in ("deepseek", "kimi", "local") else "USD"


def pricing(data, cfg):
    if not isinstance(data, dict):
        raise Problem("请设置计费方式。")
    mode = data.get("mode", "auto")
    if mode == "auto":
        return {"mode": mode}
    if mode == "free" and cfg["provider"] == "local":
        return {"mode": mode}
    if mode != "manual":
        raise Problem("只有确认不收费的本机模型可选免费。")
    return {
        "mode": mode,
        "input": decimal_field(data.get("input"), 6),
        "output": decimal_field(data.get("output"), 6),
        "cached": decimal_field(data.get("cached", ""), 6, blank=True, zero=True),
    }


@dataclass(frozen=True)
class Rate:
    incoming: int
    outgoing: int
    cached: int
    write: int
    astra: bool = False

    def reserve(self, size, output, available):
        """Estimate input conservatively. Keep room for a minimum useful output."""
        if not self.outgoing:
            return (0, None)
        inc = max(self.incoming, self.cached, self.write)
        out = self.outgoing
        if self.astra and size > 272_000:
            inc, out = 40 * PPM, 60 * PPM
        cost = inc * size
        if available is not None:
            output = min(output, (available - cost) // out)
            if output < 64:
                return None
        return (cost + output * out, output if available is not None else None)

    def fee(self, usage):
        if not self.outgoing:
            return 0
        if not isinstance(usage, dict):
            return None
        details = usage.get("input_tokens_details") or usage.get("prompt_tokens_details") or {}
        if not isinstance(details, dict):
            return None
        inp = usage.get("input_tokens", usage.get("prompt_tokens"))
        out = usage.get("output_tokens", usage.get("completion_tokens"))
        hit = details.get("cached_tokens", usage.get("prompt_cache_hit_tokens", 0))
        write = details.get("cache_write_tokens", details.get("cache_creation_tokens", 0))
        total = usage.get("total_tokens")
        if not all(type(n) is int and 0 <= n <= 10**9 for n in (inp, out, hit, write)):
            return None
        if (total is not None and (type(total) is not int or total != inp + out)) or (
            hit + write > inp or inp + out == 0
        ):
            return None
        inc, price, cached, creation = self.incoming, self.outgoing, self.cached, self.write
        if self.astra and inp > 272_000:
            inc, price, cached, creation = 16 * PPM, 60 * PPM, 800_000, 20 * PPM
        searches = usage.get("web_search_calls", 0)
        if type(searches) is not int or not 0 <= searches <= 100:
            return None
        return (
            (inp - hit - write) * inc
            + out * price
            + hit * cached
            + write * creation
            + searches * COST_USD
        )


def resolve_rate(cfg, spec, currency):
    if spec["mode"] == "free":
        return Rate(0, 0, 0, 0) if cfg["provider"] == "local" else None
    if spec["mode"] == "manual":
        inc = units(spec["input"], 6)
        return Rate(
            inc, units(spec["output"], 6), units(spec["cached"], 6) if spec["cached"] else inc, inc
        )
    p = "openai" if cfg["provider"] == "sponsor" else cfg["provider"]
    row = TARIFFS.get(p, {}).get(cfg["model"])
    if not row or row[0] != currency:
        return None
    inc, out, cached = [units(n, 6) for n in row[1:4]]
    return Rate(inc, out, cached, units(row[4], 6) if len(row) > 4 else inc, p == "openai")


def estimate_size(body):
    """Use bytes plus request overhead, and reserve separately for decoded images."""
    images = 0

    def trim(x):
        nonlocal images
        if isinstance(x, dict):
            if x.get("type") in ("input_image", "image_url"):
                images += 1
                return {"type": "image"}
            return {k: trim(v) for k, v in x.items()}
        if isinstance(x, list):
            return [trim(v) for v in x]
        return x

    raw = json.dumps(trim(body), ensure_ascii=False).encode()
    return len(raw) + 512 + images * 8192


def audio_fee(usage, currency):
    """Price a separate transcription only if its actual token split is reported."""
    if currency != "USD" or not isinstance(usage, dict):
        return None
    parts = usage.get("input_token_details") or usage.get("input_tokens_details") or {}
    if not isinstance(parts, dict):
        return None
    voice, txt, output = (
        parts.get("audio_tokens"),
        parts.get("text_tokens", 0),
        usage.get("output_tokens"),
    )
    if not all(type(n) is int and 0 <= n <= 10**9 for n in (voice, txt, output)):
        return None
    return voice * 3_000_000 + txt * 1_250_000 + output * 5_000_000
