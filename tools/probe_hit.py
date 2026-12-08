"""诊断：屏幕某点命中的窗口是谁（验证格子在桌面层是否可点）。"""
import ctypes
import sys
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.WindowFromPoint.restype = wintypes.HWND
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetAncestor.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]


def describe(px: int, py: int) -> None:
    hwnd = user32.WindowFromPoint(wintypes.POINT(px, py))
    if not hwnd:
        print(f"({px},{py}) -> 无窗口")
        return
    cls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls, 256)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    root = user32.GetAncestor(hwnd, 2)  # GA_ROOT
    rcls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(root, rcls, 256)
    print(f"({px},{py}) -> class={cls.value} pid={pid.value} root={root:#x} rootclass={rcls.value}")


for arg in sys.argv[1:]:
    x, y = arg.split(",")
    describe(int(x), int(y))
