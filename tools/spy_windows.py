"""扒某个进程的全部窗口（含子窗口）：类名、样式、父子关系、位置。

用来反推桌面整理类软件的窗口架构（是否挂进 Progman/WorkerW、是否分层、是否 child）。
"""
import ctypes
import sys
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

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
user32.GetWindow.restype = wintypes.HWND
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.IsWindowVisible.argtypes = [wintypes.HWND]

GWL_STYLE, GWL_EXSTYLE = -16, -20
STYLE_BITS = [
    (0x80000000, "POPUP"), (0x40000000, "CHILD"), (0x10000000, "VISIBLE"),
    (0x00000001, "CAPTION"), (0x00C00000, "FRAME"), (0x00080000, "SYSMENU"),
    (0x00040000, "THICKFRAME"), (0x00020000, "MINIMIZEBOX"), (0x00010000, "MAXIMIZEBOX"),
    (0x02000000, "CLIPSIBLINGS"), (0x04000000, "CLIPCHILDREN"), (0x20000000, "MINIMIZE"),
]
EX_BITS = [
    (0x00000001, "DLGMODALFRAME"), (0x00000004, "NOPARENTNOTIFY"), (0x00000008, "TOPMOST"),
    (0x00000010, "ACCEPTFILES"), (0x00000020, "TRANSPARENT"), (0x00000080, "TOOLWINDOW"),
    (0x00000100, "WINDOWEDGE"), (0x00000200, "CLIENTEDGE"), (0x00000800, "CONTEXTHELP"),
    (0x00010000, "RIGHT"), (0x00020000, "RTLREADING"), (0x00040000, "APPWINDOW"),
    (0x00080000, "LAYERED"), (0x00100000, "NOINHERITLAYOUT"),
    (0x02000000, "COMPOSITED"), (0x04000000, "NOACTIVATE"), (0x08000000, "NOACTIVATE2"),
]


def bits(val, table):
    v = val & 0xFFFFFFFF
    return "|".join(name for bit, name in table if v & bit) or "0"


rows = []


def describe(hwnd, depth):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    cls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls, 256)
    txt = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, txt, 256)
    rc = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rc))
    st = user32.GetWindowLongW(hwnd, GWL_STYLE)
    ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    par = user32.GetParent(hwnd)
    pcls = ctypes.create_unicode_buffer(128)
    if par:
        user32.GetClassNameW(par, pcls, 128)
    rows.append((depth, hwnd, pid.value, cls.value, txt.value,
                 user32.IsWindowVisible(hwnd), rc.left, rc.top,
                 rc.right - rc.left, rc.bottom - rc.top,
                 st, ex, par, pcls.value))
    user32.EnumChildWindows(hwnd, ENUMPROC(lambda h, l: describe(h, depth + 1) or True), 0)


target = int(sys.argv[1])
user32.EnumWindows(ENUMPROC(lambda h, l: describe(h, 0) or True), 0)
mine = [r for r in rows if r[2] == target]
print(f"pid {target}: {len(mine)} windows (top+child)\n")
for depth, hwnd, pid, cls, txt, vis, x, y, w, h, st, ex, par, pcls in mine:
    if w <= 1 and h <= 1:
        continue
    print(f"{'  ' * depth}[{cls}] title={txt!r} vis={int(bool(vis))} "
          f"rect=({x},{y},{w},{h})")
    print(f"{'  ' * depth}   style={st:#010x} ({bits(st, STYLE_BITS)})")
    print(f"{'  ' * depth}   exstyle={ex:#010x} ({bits(ex, EX_BITS)}) "
          f"parent={(par or 0):#x} [{pcls}]")
