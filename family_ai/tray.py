"""Optional Windows notification area host, no extra web framework or background service."""

import ctypes as c
from ctypes import wintypes as w
import threading
from pathlib import Path
import webbrowser
from .providers import Problem

CALLBACK = c.WINFUNCTYPE(c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
user = c.WinDLL("user32", use_last_error=True)
kernel = c.WinDLL("kernel32", use_last_error=True)
shell = c.WinDLL("shell32", use_last_error=True)
OPEN = 0x8000 + 215
EVENT = OPEN + 1
CLOSE = 0x10
APP = "家庭微信 AI 助手"


def signature(fn, output, *args):
    fn.argtypes = args
    fn.restype = output
    return fn


class WinClass(c.Structure):
    _fields_ = [
        ("style", w.UINT),
        ("method", CALLBACK),
        ("cbClsExtra", c.c_int),
        ("cbWndExtra", c.c_int),
        ("instance", w.HANDLE),
        ("icon", w.HANDLE),
        ("cursor", w.HANDLE),
        ("bg", w.HANDLE),
        ("menu", w.LPCWSTR),
        ("name", w.LPCWSTR),
    ]


class Notify(c.Structure):
    _fields_ = [
        ("size", w.DWORD),
        ("hwnd", w.HWND),
        ("id", w.UINT),
        ("flags", w.UINT),
        ("event", w.UINT),
        ("icon", w.HANDLE),
        ("tip", c.c_wchar * 128),
        ("state", w.DWORD),
        ("mask", w.DWORD),
        ("info", c.c_wchar * 256),
        ("version", w.UINT),
        ("title", c.c_wchar * 64),
        ("infoFlags", w.DWORD),
        ("guid", c.c_ubyte * 16),
        ("balloon", w.HANDLE),
    ]


signature(user.SetTimer, c.c_size_t, w.HWND, c.c_size_t, w.UINT, c.c_void_p)
signature(user.KillTimer, w.BOOL, w.HWND, c.c_size_t)
signature(user.FindWindowW, w.HWND, w.LPCWSTR, w.LPCWSTR)
signature(user.PostMessageW, w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
signature(user.DefWindowProcW, c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
signature(user.MessageBoxW, c.c_int, w.HWND, w.LPCWSTR, w.LPCWSTR, w.UINT)
signature(user.DestroyWindow, w.BOOL, w.HWND)
signature(user.LoadIconW, w.HANDLE, w.HANDLE, c.c_void_p)
signature(user.DestroyIcon, w.BOOL, w.HANDLE)
signature(
    user.CreateIconFromResourceEx,
    w.HANDLE,
    c.c_char_p,
    w.DWORD,
    w.BOOL,
    w.DWORD,
    c.c_int,
    c.c_int,
    w.UINT,
)
signature(user.RegisterClassW, w.ATOM, c.POINTER(WinClass))
signature(
    user.CreateWindowExW,
    w.HWND,
    w.DWORD,
    w.LPCWSTR,
    w.LPCWSTR,
    w.DWORD,
    c.c_int,
    c.c_int,
    c.c_int,
    c.c_int,
    w.HWND,
    w.HMENU,
    w.HANDLE,
    c.c_void_p,
)
signature(user.SetForegroundWindow, w.BOOL, w.HWND)
signature(user.CreatePopupMenu, w.HMENU)
signature(user.AppendMenuW, w.BOOL, w.HMENU, w.UINT, c.c_size_t, w.LPCWSTR)
signature(user.DestroyMenu, w.BOOL, w.HMENU)
signature(
    user.TrackPopupMenu, w.UINT, w.HMENU, w.UINT, c.c_int, c.c_int, c.c_int, w.HWND, c.c_void_p
)
signature(kernel.GetModuleHandleW, w.HANDLE, w.LPCWSTR)
signature(shell.Shell_NotifyIconW, w.BOOL, w.DWORD, c.POINTER(Notify))


def name(demo):
    return "FamilyWechatAssistant.Open.v1." + ("Demo" if demo else "Main")


def existing(demo):
    previous = user.FindWindowW(name(demo), None)
    return bool(previous and user.PostMessageW(previous, OPEN, 0, 0))


def alert(message):
    user.MessageBoxW(None, message, APP, 0x30)


def run(server, demo, *, check=False):
    title = APP + (" · 演示" if demo else "")
    shown = not check
    created = user.RegisterWindowMessageW("TaskbarCreated")
    tray = Notify()
    uri = server.origin + "/#" + server.access

    def show():
        if shown and not webbrowser.open(uri):
            alert("没有找到默认浏览器，请安装浏览器后重新打开。")

    def menu(hwnd):
        popup = user.CreatePopupMenu()
        try:
            user.AppendMenuW(popup, 0, 1, "打开管理页")
            user.AppendMenuW(popup, 0, 2, "退出助手")
            p = w.POINT()
            user.GetCursorPos(c.byref(p))
            user.SetForegroundWindow(hwnd)
            choice = user.TrackPopupMenu(popup, 0x102, p.x, p.y, 0, hwnd, None)
            if choice == 1:
                show()
            if (
                choice == 2
                and user.MessageBoxW(
                    hwnd, "退出将停止本程序内所有微信接收，确定退出吗？", title, 0x124
                )
                == 6
            ):
                user.PostMessageW(hwnd, CLOSE, 0, 0)
        finally:
            user.DestroyMenu(popup)

    warning_count = -1

    def notify():
        nonlocal warning_count
        try:
            count, fresh = server.app.fee_alerts()
            if fresh or count != warning_count:
                tray.flags = 1 | 2 | 4
                tray.tip = title + (" · 有费用提醒" if count else "")
                if fresh:
                    tray.title = "家庭助手 · 费用提醒"
                    tray.info = (
                        "有成员达到费用提醒线、需要核对用量或切换了模型。请打开家人列表查看。"
                    )
                    tray.infoFlags = 1
                    tray.flags |= 16
                shell.Shell_NotifyIconW(1, c.byref(tray))
                tray.flags = 1 | 2 | 4
                warning_count = count
        except Exception:
            # Notification delivery does not gate replies.
            pass

    @CALLBACK
    def process(hwnd, msg, wp, lp):
        if msg == CLOSE:
            user.KillTimer(hwnd, 1)
            user.DestroyWindow(hwnd)
        elif msg == 0x113 and wp == 1:
            notify()
        elif msg == 2:
            if shown:
                shell.Shell_NotifyIconW(2, c.byref(tray))
            user.PostQuitMessage(0)
        elif msg == EVENT and lp == 0x205:
            menu(hwnd)
        elif msg == OPEN or (msg == EVENT and lp == 0x202):
            show()
        elif msg == created and shown:
            shell.Shell_NotifyIconW(0, c.byref(tray))
        else:
            return user.DefWindowProcW(hwnd, msg, wp, lp)
        return 0

    module = kernel.GetModuleHandleW(None)
    cls = WinClass()
    cls.method, cls.name, cls.instance = process, name(demo) + (".check" if check else ""), module
    if not user.RegisterClassW(c.byref(cls)):
        raise Problem("托盘启动失败，请用命令行模式运行。")
    hwnd = user.CreateWindowExW(0, cls.name, title, 0, 0, 0, 0, 0, None, None, module, None)
    if not hwnd:
        raise Problem("无法创建后台窗口。")
    tray.size, tray.hwnd, tray.id, tray.flags, tray.event = c.sizeof(Notify), hwnd, 1, 7, EVENT
    tray.tip = title
    png = Path(__file__).parent / "web" / "tray.png"
    icon = None
    if png.exists():
        data = png.read_bytes()
        icon = user.CreateIconFromResourceEx(data, len(data), True, 0x30000, 32, 32, 0)
    tray.icon = icon or user.LoadIconW(None, 32512)
    if shown and not shell.Shell_NotifyIconW(0, c.byref(tray)):
        user.DestroyWindow(hwnd)
        raise Problem("托盘不可用，请用控制台模式打开。")
    http = threading.Thread(target=server.serve_forever, daemon=True)
    http.start()
    try:
        server.app.begin()
        if shown and not demo:
            user.SetTimer(hwnd, 1, 12500, None)
        user.PostMessageW(hwnd, CLOSE if check else OPEN, 0, 0)
        m = w.MSG()
        while user.GetMessageW(c.byref(m), None, 0, 0) > 0:
            user.TranslateMessage(c.byref(m))
            user.DispatchMessageW(c.byref(m))
    finally:
        server.shutdown()
        if icon:
            user.DestroyIcon(icon)
