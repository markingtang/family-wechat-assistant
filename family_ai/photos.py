"""Optional in-memory image support. No media cache, external upload or fallback CDN."""

import base64
import io
import urllib.parse
import urllib.request
from .providers import Failure, NoRedirect

ALLOWED = frozenset(
    {
        "novac2c.cdn.weixin.qq.com",
        "ilinkai.weixin.qq.com",
        "wx.qlogo.cn",
        "thirdwx.qlogo.cn",
        "res.wx.qq.com",
        "mmbiz.qpic.cn",
        "mmbiz.qlogo.cn",
    }
)
MAX = 8 * 1024 * 1024


def available():
    try:
        from PIL import Image, ImageOps
        from cryptography.hazmat.primitives.ciphers import Cipher

        return bool(Image and ImageOps and Cipher)
    except (ImportError, OSError):
        return False


def origin(media):
    query = media.get("encrypt_query_param")
    if query:
        return (
            "https://novac2c.cdn.weixin.qq.com/c2c/download?encrypted_query_param="
            + urllib.parse.quote(query, safe="")
        )
    url = media.get("full_url") or ""
    parts = urllib.parse.urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.netloc not in ALLOWED
        or parts.fragment
        or any(x in url for x in "\\\n\r\t")
    ):
        raise Failure("unsupported")
    return url


def fetch_photo(media):
    from PIL import Image, ImageOps
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives.padding import PKCS7

    req = urllib.request.Request(origin(media), headers={"Accept-Encoding": "identity"})
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=16) as r:
        raw = r.read(MAX + 1)
    if not raw or len(raw) > MAX:
        raise Failure("unsupported")
    if media.get("hexkey") or media.get("aes_key"):
        # The transport provides the original key for this specific incoming image.
        key = (
            bytes.fromhex(media["hexkey"])
            if media.get("hexkey")
            else base64.b64decode(media["aes_key"], validate=True)
        )
        if len(key) == 32:
            key = bytes.fromhex(key.decode("ascii"))
        if len(key) != 16:
            raise Failure("format")
        dec = Cipher(algorithms.AES(key), modes.ECB()).decryptor()
        unpad = PKCS7(128).unpadder()
        raw = unpad.update(dec.update(raw) + dec.finalize()) + unpad.finalize()
    with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG", "WEBP", "GIF")) as im:
        if im.width * im.height > 18_000_000 or getattr(im, "n_frames", 1) > 1:
            raise Failure("unsupported")
        im.thumbnail((1600, 1600))
        out = io.BytesIO()
        ImageOps.exif_transpose(im).convert("RGB").save(out, format="JPEG", quality=86)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()
