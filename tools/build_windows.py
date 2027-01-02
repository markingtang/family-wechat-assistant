"""Create a portable Windows x64 release from the explicit source list and verified artifacts.

Run from the project folder with Python 3.11 or later. The build process never
imports the application, reads runtime state or installs the downloaded packages.
"""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import urllib.request
import zipfile
import io

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    "LICENSE",
    "README.md",
    "README.en.md",
    "THIRD_PARTY_NOTICES.md",
    "SECURITY.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "Start.cmd",
    "Demo.cmd",
    "使用说明.txt",
    "family_ai/__init__.py",
    "family_ai/__main__.py",
    "family_ai/tray.py",
    "family_ai/pricing.py",
    "family_ai/budget.py",
    "family_ai/recovery.py",
    "family_ai/instance.py",
    "family_ai/photos.py",
    "family_ai/providers.py",
    "family_ai/public_search.py",
    "family_ai/auto_search.py",
    "family_ai/service.py",
    "family_ai/store.py",
    "family_ai/vault.py",
    "family_ai/wechat.py",
    "family_ai/web/index.html",
    "family_ai/web/mark.svg",
    "family_ai/web/tray.png",
    "family_ai/web/standalone.js",
    "family_ai/web/panel.js",
    "family_ai/web/panel.css",
    "docs/members.png",
    "docs/settings.png",
    "docs/budget.md",
    "docs/budget.png",
]


def verify(name):
    if (
        not name
        or name.startswith("/")
        or ".." in PurePosixPath(name).parts
        or ":" in name
        or "\\" in name
    ):
        raise ValueError("Unsafe archive path")
    return name


def artifact(package, cache, offline):
    name = verify(package["filename"])
    if "/" in name or not package["url"].startswith(
        ("https://www.python.org/ftp/python/", "https://files.pythonhosted.org/packages/")
    ):
        raise ValueError("Unexpected package source")
    target = cache / name
    if not target.exists() and not offline:
        with urllib.request.urlopen(package["url"], timeout=90) as response:
            raw = response.read(40_000_000)
        if hashlib.sha256(raw).hexdigest() != package["hash"]:
            raise ValueError("Checksum mismatch: " + name)
        target.write_bytes(raw)
    raw = target.read_bytes()
    if hashlib.sha256(raw).hexdigest() != package["hash"]:
        raise ValueError("Checksum mismatch: " + name)
    return raw


def build(dest, cache, offline):
    if dest.exists():
        raise FileExistsError("Choose a new output path")
    cache.mkdir(parents=True, exist_ok=True)
    contents = {}
    manifest = ROOT / "tools" / "windows-lock.json"
    packages = json.loads(manifest.read_text("utf8"))
    for package in packages:
        runtime = package["name"] == "python"
        prefix = "runtime/" if runtime else "runtime/lib/"
        with zipfile.ZipFile(io.BytesIO(artifact(package, cache, offline))) as source:
            for info in source.infolist():
                if info.is_dir():
                    continue
                path = prefix + verify(info.filename)
                if path in contents:
                    raise ValueError("Duplicate archive path")
                data = source.read(info)
                if path.endswith("._pth") and runtime:
                    data = b"python314.zip\r\n.\r\nlib\r\n..\r\n"
                contents[path] = data
    for name in FILES:
        src = ROOT / verify(name)
        if src.resolve() != src or not src.is_file():
            raise ValueError("Missing or linked source: " + name)
        data = src.read_bytes()
        if name.endswith(".cmd"):
            data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        contents[name] = data
    contents["windows-lock.json"] = manifest.read_bytes()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "x", zipfile.ZIP_DEFLATED, compresslevel=8) as out:
        for name, data in sorted(contents.items()):
            info = zipfile.ZipInfo(
                "Family-WeChat-Assistant/" + name, date_time=(2026, 12, 31, 0, 0, 0)
            )
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            out.writestr(info, data)
    with zipfile.ZipFile(dest) as out:
        bad = out.testzip()
        if bad:
            raise ValueError("Archive corrupted: " + bad)
    print(hashlib.sha256(dest.read_bytes()).hexdigest() + "  " + dest.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    build(args.out, args.cache, args.offline)
