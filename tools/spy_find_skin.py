"""全局搜 TXMiniSkin / 桌面整理 相关窗口，不管属于哪个进程。"""
import ctypes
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
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN]
gdi32.GetRgnBox.argtypes = [wintypes.HRGN, ctypes.POINTER(wintypes.RECT)]
gdi32.CreateRectRgn.restype = wintypes.HRGN
gdi32.CreateRectRgn.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
user32.GetWindow.restype = wintypes.HWND
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]

hits = []


def visit(hwnd, depth):
    cls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls, 256)
    txt = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, txt, 256)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    rc = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rc))
    w, h = rc.right - rc.left, rc.bottom - rc.top
    interesting = ("TXMiniSkin" in cls.value or "桌面整理" in txt.value
                   or "DeskGo" in txt.value or "Desktop" in cls.value)
    if interesting and w > 30 and h > 30:
        st = user32.GetWindowLongW(hwnd, -16) & 0xFFFFFFFF
        ex = user32.GetWindowLongW(hwnd, -20) & 0xFFFFFFFF
        hreg = gdi32.CreateRectRgn(0, 0, 0, 0)
        rt = user32.GetWindowRgn(hwnd, hreg)
        box = wintypes.RECT()
        gdi32.GetRgnBox(hreg, ctypes.byref(box))
        gdi32.DeleteObject(hreg)
        hits.append((depth, hwnd, pid.value, cls.value, txt.value, user32.IsWindowVisible(hwnd),
                     (rc.left, rc.top, w, h), st, ex, rt,
                     (box.left, box.top, box.right - box.left, box.bottom - box.top)))
    user32.EnumChildWindows(hwnd, ENUMPROC(lambda hh, l: (visit(hh, depth + 1), True)[1]), 0)


user32.EnumWindows(ENUMPROC(lambda h, l: (visit(h, 0), True)[1]), 0)

print(f"命中 {len(hits)} 个窗口\n")
for depth, hwnd, pid, cls, txt, vis, rect, st, ex, rt, box in hits:
    print(f"{'  ' * depth}hwnd={hwnd:#x} pid={pid} [{cls}] {txt!r} vis={int(bool(vis))} rect={rect}")
    print(f"{'  ' * depth}  style={st:#010x} ex={ex:#010x} "
          f"(LAYERED={bool(ex & 0x80000)} TRANSPARENT={bool(ex & 0x20)} "
          f"ACCEPTFILES={bool(ex & 0x10)} NOACTIVATE={bool(ex & 0x08000000)} "
          f"TOOLWINDOW={bool(ex & 0x80)})")
    print(f"{'  ' * depth}  region type={rt} box={box}")
    for label, gwi in (("prev", 3), ("next", 2)):
        nb = user32.GetWindow(hwnd, gwi)
        if nb:
            c2 = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(nb, c2, 128)
            p2 = wintypes.DWORD()
            user32.GetWindowThreadProcessId(nb, ctypes.byref(p2))
            print(f"{'  ' * depth}  {label}: [{c2.value}] pid={p2.value}")
