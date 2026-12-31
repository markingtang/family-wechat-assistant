"""Windows kernel handles release automatically on exit, including crashes."""

import ctypes as ct
import hashlib
import os
from ctypes import wintypes as wt

from .providers import Problem


class Lease:
    def __init__(self, scope):
        self.handle = None
        if os.name != "nt":
            raise Problem("请在 Windows 上使用正式存储，其他系统可用 --demo。")
        api = ct.WinDLL("kernel32.dll", use_last_error=True)
        acquire = api.CreateMutexW
        acquire.argtypes = [ct.c_void_p, wt.BOOL, wt.LPCWSTR]
        acquire.restype = wt.HANDLE
        self.release = api.CloseHandle
        self.release.argtypes = [wt.HANDLE]
        self.release.restype = wt.BOOL
        key = hashlib.sha256(scope.encode()).hexdigest()
        ct.set_last_error(0)
        self.handle = acquire(None, False, "Global\\FamilyWechatAssistant." + key)
        if not self.handle or ct.get_last_error() == 183:
            self.close()
            raise Problem("这个助手已在运行，请回到原来的窗口。")

    def close(self):
        if self.handle:
            self.release(self.handle)
            self.handle = None

    def __del__(self):
        self.close()
