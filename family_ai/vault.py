"""Windows account-bound data protection. No plaintext fallback on unsupported systems."""

import ctypes as ct
import json
import os
from pathlib import Path
from ctypes import wintypes as wt


class VaultError(RuntimeError):
    pass


class Blob(ct.Structure):
    _fields_ = [("length", wt.DWORD), ("content", ct.c_void_p)]


def default_data_path():
    if os.name != "nt":
        raise VaultError("持久保存需要 Windows。可用 --demo 体验。")
    return Path(os.environ["LOCALAPPDATA"]) / "FamilyWechatAssistant"


class WindowsVault:
    def __init__(self):
        if os.name != "nt":
            raise VaultError("此版本的持久保存需要 Windows。")
        crypt = ct.WinDLL("crypt32.dll", use_last_error=True)
        self.protect = crypt.CryptProtectData
        self.unprotect = crypt.CryptUnprotectData
        for func in (self.protect, self.unprotect):
            func.argtypes = (
                ct.POINTER(Blob),
                ct.c_void_p,
                ct.POINTER(Blob),
                ct.c_void_p,
                ct.c_void_p,
                wt.DWORD,
                ct.POINTER(Blob),
            )
            func.restype = wt.BOOL
        self.release = ct.WinDLL("kernel32.dll").LocalFree
        self.release.argtypes = [ct.c_void_p]
        self.release.restype = ct.c_void_p

    def _run(self, fn, label, raw):
        src = ct.create_string_buffer(raw)
        binding = ("family-ai/v1/" + label).encode("utf-8")
        salt = ct.create_string_buffer(binding)
        source, entropy = Blob(len(raw), ct.addressof(src)), Blob(len(binding), ct.addressof(salt))
        target = Blob()
        try:
            if not fn(ct.byref(source), None, ct.byref(entropy), None, None, 1, ct.byref(target)):
                raise VaultError("无法打开本机记录。请使用保存时的 Windows 账号。")
            return ct.string_at(target.content, target.length)
        finally:
            ct.memset(src, 0, len(raw))
            if target.content:
                ct.memset(target.content, 0, target.length)
                self.release(target.content)

    def seal(self, label, value):
        raw = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        return b"FA1\0" + self._run(self.protect, label, raw)

    def open(self, label, raw):
        if not isinstance(raw, bytes) or not raw.startswith(b"FA1\0"):
            raise VaultError("记录格式不正确，已停止读取。")
        return json.loads(self._run(self.unprotect, label, raw[4:]))


class DemoVault:
    """Only for an in-memory database with fabricated data. Cannot be used on disk."""

    in_memory_only = True

    def seal(self, label, value):
        return json.dumps([label, value], ensure_ascii=False).encode()

    def open(self, label, raw):
        actual, obj = json.loads(raw)
        if actual != label:
            raise VaultError("记录与成员不匹配。")
        return obj
