"""托盘图标：独立线程消息循环 + 原生右键菜单。"""
from __future__ import annotations

import ctypes
import queue
import threading
from ctypes import wintypes

from PIL import Image, ImageDraw

from . import winapi as W

NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x01, 0x02, 0x04
WM_TRAY = 0x8000 + 1

WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205
WM_LBUTTONDBLCLK = 0x0203
WM_COMMAND = 0x0111
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002

MF_STRING = 0x0000
MF_CHECKED = 0x0008
MF_GRAYED = 0x0001
MF_SEPARATOR = 0x0800
TPM_RETURNCMD = 0x0100
TPM_RIGHTBUTTON = 0x0002

user32 = W.user32
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
gdi32 = W.gdi32


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", ctypes.c_ubyte * 16),
        ("hBalloonIcon", wintypes.HICON),
    ]


shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
shell32.Shell_NotifyIconW.restype = wintypes.BOOL
user32.CreatePopupMenu.restype = wintypes.HMENU
user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, wintypes.HWND, ctypes.c_void_p]
user32.TrackPopupMenu.restype = ctypes.c_int
user32.DestroyMenu.argtypes = [wintypes.HMENU]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, W.WPARAM, W.LPARAM]


def tray_image(size: int = 32) -> Image.Image:
    """画一个「格子」形状的托盘图标。"""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = max(3, size // 5)
    d.rounded_rectangle([1, 1, size - 1, size - 1], radius=r, fill=(44, 112, 232, 255))
    pad = max(2, size // 7)
    gap = max(1, size // 12)
    cell = (size - pad * 2 - gap) // 2
    for i in range(2):
        for j in range(2):
            x = pad + i * (cell + gap)
            y = pad + j * (cell + gap)
            d.rounded_rectangle([x, y, x + cell, y + cell], radius=max(1, cell // 4),
                                fill=(255, 255, 255, 235))
    return img


class Tray:
    """托盘：线程里跑消息循环，命令通过队列回到主线程。"""

    def __init__(self, app, log=None):
        self.app = app
        self.log = log or (lambda msg: None)
        self.cmds: queue.Queue = queue.Queue()
        self._menu_spec: list[tuple] = []   # (id, label, enabled, checked) 或 ("-",)
        self._menu_lock = threading.Lock()
        self._stop = threading.Event()
        self._hwnd = None
        self._hicon = None
        self._thread: threading.Thread | None = None
        self._proc = None
        self._ready = threading.Event()
        self.add_ok = False

    # ------------------------------------------------------------------
    def set_menu(self, spec: list[tuple]) -> None:
        with self._menu_lock:
            self._menu_spec = list(spec)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="DeskFenceTray", daemon=True)
        self._thread.start()
        self._ready.wait(2.0)

    def stop(self) -> None:
        self._stop.set()
        if self._hwnd:
            try:
                user32.PostMessageW(self._hwnd, WM_CLOSE, 0, 0)
            except Exception:
                pass
        if self._thread:
            self._thread.join(1.5)

    # ------------------------------------------------------------------
    def _popup(self) -> None:
        with self._menu_lock:
            spec = list(self._menu_spec)
        menu = user32.CreatePopupMenu()
        ids = []
        for item in spec:
            if item and item[0] == "-":
                user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
                continue
            mid, label, enabled, checked = item
            flags = MF_STRING
            if not enabled:
                flags |= MF_GRAYED
            if checked:
                flags |= MF_CHECKED
            user32.AppendMenuW(menu, flags, mid, label)
            ids.append(mid)
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(self._hwnd)
        cmd = user32.TrackPopupMenu(menu, TPM_RETURNCMD | TPM_RIGHTBUTTON,
                                    pt.x, pt.y, 0, self._hwnd, None)
        user32.PostMessageW(self._hwnd, 0, 0, 0)
        user32.DestroyMenu(menu)
        if cmd:
            self.cmds.put(("menu", int(cmd)))

    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_TRAY:
                ev = int(lparam) & 0xFFFF
                if ev in (WM_RBUTTONUP,):
                    self._popup()
                    return 0
                if ev in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                    self.cmds.put(("click", 0))
                    return 0
            elif msg == WM_CLOSE:
                user32.DestroyWindow(hwnd)
                return 0
            elif msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
        except Exception:
            pass
        return W.user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _run(self) -> None:
        try:
            W.co_init()
            proc_type = ctypes.WINFUNCTYPE(W.LRESULT, wintypes.HWND, wintypes.UINT,
                                           W.WPARAM, W.LPARAM)
            self._proc = proc_type(self._wndproc)
            cls_name = "DeskFenceTrayWnd"
            wc = W.WNDCLASSW()
            wc.style = 0
            wc.lpfnWndProc = ctypes.cast(self._proc, ctypes.c_void_p)
            wc.hInstance = W.kernel32.GetModuleHandleW(None)
            wc.lpszClassName = cls_name
            atom = user32.RegisterClassW(ctypes.byref(wc))
            hwnd = user32.CreateWindowExW(0, cls_name, "DeskFence", 0, 0, 0, 0, 0,
                                          None, None, W.kernel32.GetModuleHandleW(None), None)
            if not hwnd:
                self._ready.set()
                return
            self._hwnd = hwnd
            self._hicon = W.image_to_hicon(tray_image(32))
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = hwnd
            nid.uID = 1
            nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
            nid.uCallbackMessage = WM_TRAY
            nid.hIcon = self._hicon
            nid.szTip = "桌格 —— 桌面整理"
            ctypes.set_last_error(0)
            ok = shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
            err = ctypes.get_last_error()
            self.add_ok = bool(ok)
            self.log(f"tray hwnd={hwnd:#x} hicon={self._hicon or 0:#x} cbSize={nid.cbSize} "
                     f"add_ok={self.add_ok} err={err}")
            self._ready.set()
            msg = wintypes.MSG()
            while not self._stop.is_set():
                r = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if r <= 0:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            nid.uFlags = 0
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
        except Exception:
            import traceback
            self.log("tray 异常: " + traceback.format_exc().replace("\n", " | "))
            self._ready.set()
