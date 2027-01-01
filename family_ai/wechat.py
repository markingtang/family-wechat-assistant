"""Small iLink adapter for one-to-one conversations. No desktop-chat access.

Protocol interoperability reference: Hermes Agent gateway/platforms/weixin.py (MIT).
"""

import base64
import hashlib
import re
import secrets
import urllib.parse
from .providers import Failure, Problem, request_json

HOME = "https://ilinkai.weixin.qq.com"
APP = {"iLink-App-Id": "bot", "iLink-App-ClientVersion": str(2 * 65536 + 2 * 256)}
HOST = re.compile(r"(?:[a-z0-9-]+\.)*(?:weixin\.qq\.com|wechat\.com)")


def receipt_kind(result):
    """Keep an HTTP submission distinct from an explicit service acknowledgement."""
    if not isinstance(result, dict):
        return "uncertain"
    codes = [result[k] for k in ("ret", "errcode") if k in result]
    if result.get("error") or result.get("success") is False:
        return "rejected"
    if any(
        type(c) is int and c != 0 or isinstance(c, str) and re.fullmatch(r"-?[1-9]\d*", c)
        for c in codes
    ):
        return "rejected"
    if codes and all((type(c) is int and c == 0) or c == "0" for c in codes):
        return "accepted"
    if not result:
        return "submitted"
    return "uncertain"


def trusted_base(base):
    if not isinstance(base, str) or not re.fullmatch(r"https://[a-z0-9.-]+/?", base):
        raise Failure("format")
    name = urllib.parse.urlsplit(base).hostname
    if not HOST.fullmatch(name or "") or not name.startswith("ilink"):
        raise Failure("format")
    return base.rstrip("/")


def qr_matrix(link):
    try:
        import qrcode
    except ImportError:
        raise Problem("请安装随附的二维码依赖后再绑定微信。") from None
    if not isinstance(link, str) or not 1 <= len(link) <= 1400:
        raise Failure("format")
    code = qrcode.QRCode(box_size=1, border=4, error_correction=qrcode.constants.ERROR_CORRECT_M)
    code.add_data(link)
    return ["".join("1" if dot else "0" for dot in line) for line in code.get_matrix()]


def valid_text(s, maximum):
    return isinstance(s, str) and 0 < len(s) <= maximum and all(ord(c) > 31 for c in s)


STOP_WORDS = frozenset({"暂停助手", "停止自动回复", "停止接收", "停止服务", "/stop"})


def incoming(message, b, cfg):
    """Never use untrusted text to choose a profile or reply target."""
    if not isinstance(message, dict):
        return None
    if (
        message.get("from_user_id") != b["peer"]
        or message.get("room_id")
        or message.get("chat_room_id")
        or message.get("to_user_id") not in (None, "", b["bot"])
        or message.get("message_type", message.get("msg_type", 1)) != 1
    ):
        return None
    ctx = message.get("context_token")
    marker = message.get("message_id") or message.get("seq")
    if not marker or not isinstance(marker, (str, int)) or len(str(marker)) > 250:
        return None
    try:
        when = float(message.get("create_time_ms") or message.get("create_time") or 0)
        when = when / 1000 if when > 10**11 else when
    except (TypeError, ValueError, OverflowError):
        when = 0
    parts = []
    image = None
    items = message.get("item_list")
    if not isinstance(items, list):
        return None
    typed = True
    for part in items:
        if not isinstance(part, dict) or type(part.get("type")) is not int:
            continue
        key = {1: "text_item", 2: "image_item", 3: "voice_item"}.get(part.get("type"))
        value = part.get(key)
        if not isinstance(value, dict):
            continue
        if key == "image_item" and cfg["images"] and image is None:
            media = value.get("media")
            if isinstance(media, dict):
                image = {
                    k: media[k]
                    for k in ("encrypt_query_param", "full_url", "aes_key")
                    if valid_text(media.get(k), 16384)
                }
                if valid_text(value.get("aeskey"), 64):
                    image["hexkey"] = value["aeskey"]
        if key == "text_item" or (key == "voice_item" and cfg["voice"]):
            text = value.get("text")
            if isinstance(text, str) and text.strip():
                typed = typed and key == "text_item"
                parts.append(text.strip())
    text = "\n".join(parts)
    skip = not (text or image) or len(text) > 12000 or not valid_text(ctx, 8192)
    return dict(
        peer=b["peer"],
        bot=b["bot"],
        id=str(marker),
        time=when,
        context=ctx if not skip else "",
        text=text if not skip else "",
        image=image if not skip else None,
        skip=skip,
        typed=typed,
        single_public_input=(
            len(items) == 1
            and isinstance(items[0], dict)
            and not items[0].get("ref_msg")
            and not image
        ),
        stop=text in STOP_WORDS,
    )


def split_text(text, char_limit=1800, byte_limit=3500):
    """Keep the exact original, including newlines and indentation, across all parts."""
    if not text.strip() or not char_limit or byte_limit < 4:
        raise Failure("format")
    rows = []
    offset = 0
    while offset < len(text):
        end = offset
        size = 0
        soft = 0
        for i in range(offset, min(offset + char_limit, len(text))):
            size += len(text[i].encode("utf8"))
            if size > byte_limit:
                break
            end = i + 1
            if text[i] in "\n。！？!?":
                soft = end
        if end == offset:
            raise Failure("format")
        if end < len(text) and soft > offset + (end - offset) * 0.65:
            end = soft
        chunk = text[offset:end]
        if not chunk.strip() or len(rows) >= 12:
            raise Failure("format")
        rows.append(chunk)
        offset = end
    return rows


class WeChat:
    def __init__(self, http=request_json):
        self.http = http

    def code(self):
        obj = self.http(HOME + "/ilink/bot/get_bot_qrcode?bot_type=3", APP, timeout=18)
        token = obj.get("qrcode")
        if not valid_text(token, 2048):
            raise Problem("微信没有返回绑定码，请稍后重试。")
        return token, qr_matrix(obj.get("qrcode_img_content") or token)

    def scan(self, base, token):
        url = (
            trusted_base(base)
            + "/ilink/bot/get_qrcode_status?"
            + urllib.parse.urlencode({"qrcode": token})
        )
        obj = self.http(url, APP, timeout=40)
        state = obj.get("status", "wait")
        if state == "confirmed":
            profile = dict(
                bot=obj.get("ilink_bot_id"),
                peer=obj.get("ilink_user_id"),
                token=obj.get("bot_token"),
                base=trusted_base(obj.get("baseurl") or HOME),
            )
            if not all(
                valid_text(profile[k], n) for k, n in [("bot", 512), ("peer", 512), ("token", 4096)]
            ):
                raise Problem("微信未提供完整的对应身份，请重新扫码。")
            return "confirmed", profile
        if state == "scaned_but_redirect":
            return "confirming", trusted_base("https://" + str(obj.get("redirect_host", "")))
        if state == "expired":
            return "expired", base
        return ("confirming" if state in ("scaned", "scanned") else "waiting"), base

    def _post(self, b, method, payload, timeout):
        uin = base64.b64encode(str(secrets.randbits(32)).encode()).decode()
        headers = dict(
            APP, Authorization="Bearer " + b["token"], AuthorizationType="ilink_bot_token"
        )
        headers["X-WECHAT-UIN"] = uin
        return self.http(
            trusted_base(b["base"]) + "/ilink/bot/" + method,
            headers,
            {**payload, "base_info": {"channel_version": "2.2.0"}},
            timeout=timeout,
        )

    def poll(self, b, cursor):
        obj = self._post(b, "getupdates", {"get_updates_buf": cursor}, 43)
        if obj.get("ret") or obj.get("errcode"):
            if -14 in (obj.get("errcode"), obj.get("ret")):
                raise Failure("auth")
            raise Failure("offline")
        messages = obj.get("msgs") or []
        if not isinstance(messages, list):
            raise Failure("format")
        return obj.get("get_updates_buf") or cursor, messages

    def send(self, b, context, source, part, text):
        mid = "family-" + hashlib.sha256((source + "/" + str(part)).encode()).hexdigest()[:32]
        payload = dict(
            from_user_id="",
            to_user_id=b["peer"],
            client_id=mid,
            message_type=2,
            message_state=2,
            context_token=context,
            item_list=[dict(type=1, text_item=dict(text=text))],
        )
        result = self._post(b, "sendmessage", dict(msg=payload), 16)
        kind = receipt_kind(result)
        return "uncertain" if kind == "submitted" else kind
