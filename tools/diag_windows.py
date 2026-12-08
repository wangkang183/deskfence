"""诊断：列出所有 DeskFence 相关顶层窗口（pid=0 表示全部进程）。"""
import ctypes
import sys
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

GWL_EXSTYLE = -20
target = int(sys.argv[1]) if len(sys.argv) > 1 else 0
rows = []


def cb(hwnd, lp):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    cls = buf.value
    if not cls.startswith("DeskFence") and not cls.startswith("Tk"):
        return True
    if target and pid.value != target:
        return True
    rc = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rc))
    title = ctypes.create_unicode_buffer(128)
    user32.GetWindowTextW(hwnd, title, 128)
    rows.append((pid.value, hwnd, cls, title.value, user32.IsWindowVisible(hwnd),
                 (rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top),
                 user32.GetWindowLongW(hwnd, GWL_EXSTYLE)))
    return True


user32.EnumWindows(WNDENUMPROC(cb), 0)
print(f"{len(rows)} windows")
for pid, hwnd, cls, title, vis, (x, y, w, h), ex in rows:
    print(f"  pid={pid:<7} hwnd={hwnd:#x} {cls:<20} '{title}' vis={int(bool(vis))} "
          f"rect=({x},{y},{w},{h}) ex={ex:#x}")
