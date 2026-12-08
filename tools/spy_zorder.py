"""按 z 序（从上到下）列出桌面层相关窗口，看各家整理软件插在哪一层。"""
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [ENUMPROC, wintypes.LPARAM]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wintypes.HWND]

order = []


def cb(hwnd, lp):
    cls = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, cls, 128)
    txt = ctypes.create_unicode_buffer(128)
    user32.GetWindowTextW(hwnd, txt, 128)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    ex = user32.GetWindowLongW(hwnd, -20) & 0xFFFFFFFF
    rc = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rc))
    order.append((hwnd, cls.value, txt.value, pid.value, bool(ex & 0x80000),
                  bool(ex & 0x8), user32.IsWindowVisible(hwnd),
                  (rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top)))
    return True


user32.EnumWindows(ENUMPROC(cb), 0)
print("z 序（从上到下，只列出桌面层/工具层相关的）:")
skip = {"tooltips_class32", "MSCTFIME UI", "IME", "DummyDWMListenerWindow",
        "Tao Thread Event Target", "GDI+ Hook Window Class"}
for i, (hwnd, cls, txt, pid, layered, topmost, vis, rect) in enumerate(order):
    if not vis or cls in skip:
        continue
    full = rect[2] >= 2500 and rect[3] >= 1300
    if not (full or "TXMiniSkin" in cls or "SHELLDLL" in cls or "Progman" in cls
            or "WorkerW" in cls or "Q360" in cls or "DeskFence" in cls
            or rect[3] < 600 and rect[2] < 1500):
        continue
    tag = []
    if cls == "SHELLDLL_DefView":
        tag.append("<<< 桌面图标层")
    if "DeskFence" in cls:
        tag.append("<<< 我的格子")
    if "TXMiniSkin" in cls:
        tag.append("<<< 腾讯桌面整理")
    if "Q360" in cls or "WaterMark" in cls:
        tag.append("<<< 360 水印")
    print(f"  {i:3d} [{cls:<28}] {txt[:24]!r:<26} pid={pid:<6} "
          f"layered={int(layered)} topmost={int(topmost)} rect={rect} {' '.join(tag)}")
