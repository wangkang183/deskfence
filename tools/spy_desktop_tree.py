"""枚举「桌面子树」里的窗口（Progman / WorkerW / Desktop 的子孙），并按 z 序输出。

桌面整理类软件通常用 SetParent 把自己的窗口塞进 Progman，
这样它会跟着桌面一起被遮挡/显示，EnumWindows 却看不到它。
"""
import ctypes
import sys
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [ENUMPROC, wintypes.LPARAM]
user32.EnumChildWindows.argtypes = [wintypes.HWND, ENUMPROC, wintypes.LPARAM]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetParent.restype = wintypes.HWND
user32.GetParent.argtypes = [wintypes.HWND]
user32.GetAncestor.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.GetWindow.restype = wintypes.HWND
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN]
gdi32.GetRgnBox.argtypes = [wintypes.HRGN, ctypes.POINTER(wintypes.RECT)]
gdi32.CreateRectRgn.restype = wintypes.HRGN
gdi32.CreateRectRgn.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]

GWL_STYLE, GWL_EXSTYLE = -16, -20
target = int(sys.argv[1]) if len(sys.argv) > 1 else 0
rows = []


def add(hwnd, depth, via):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    cls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls, 256)
    txt = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, txt, 256)
    rc = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rc))
    st = user32.GetWindowLongW(hwnd, GWL_STYLE) & 0xFFFFFFFF
    ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF
    par = user32.GetParent(hwnd) or 0
    rgn_type, rgn_box = None, None
    h = gdi32.CreateRectRgn(0, 0, 0, 0)
    try:
        r = user32.GetWindowRgn(hwnd, h)
        rgn_type = int(r)
        if rgn_type and rgn_type != 1:
            box = wintypes.RECT()
            if gdi32.GetRgnBox(h, ctypes.byref(box)) and gdi32.GetRgnBox(h, ctypes.byref(box)):
                rgn_box = (box.left, box.top, box.right - box.left, box.bottom - box.top)
    finally:
        gdi32.DeleteObject(h)
    if target and pid.value != target:
        return True
    rows.append((depth, via, hwnd, pid.value, cls.value, txt.value,
                 user32.IsWindowVisible(hwnd), rc.left, rc.top,
                 rc.right - rc.left, rc.bottom - rc.top, st, ex, par, rgn_type, rgn_box))
    user32.EnumChildWindows(hwnd, ENUMPROC(lambda hh, l: add(hh, depth + 1, "child")), 0)
    return True


progman = user32.FindWindowW("Progman", None)
progman_id = progman

# WorkerW 们
workers = []
w = None
while True:
    w = user32.FindWindowExW(None, w, "WorkerW", None)
    if not w:
        break
    workers.append(w)

print(f"Progman={progman:#x}  WorkerW={[hex(x) for x in workers]}")
add(progman, 0, "Progman")
for wk in workers:
    add(wk, 1, "WorkerW")

print(f"\n共 {len(rows)} 个（pid 过滤={'全部' if not target else target}）\n")
for (depth, via, hwnd, pid, cls, txt, vis, x, y, w_, h_, st, ex, par, rgn, box) in rows:
    if w_ <= 1 and h_ <= 1:
        continue
    print(f"{'  ' * depth}{via:<7} [{cls}] {txt!r} pid={pid} vis={int(bool(vis))} "
          f"rect=({x},{y},{w_},{h_})")
    print(f"{'  ' * depth}    style={st:#010x} ex={ex:#010x} parent={par:#x} "
          f"rgn={rgn}{(' ' + str(box)) if box else ''}")
