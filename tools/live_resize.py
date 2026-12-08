"""对运行中的实例做一次真实拖动测试：抓右边缘 +60px，看窗口是否真的变宽。"""
import ctypes
import sys
import time
from ctypes import wintypes

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(
    __import__("os").path.abspath(__file__))))

from app import render
from app import winapi as W

user32 = W.user32
ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [ENUM, wintypes.LPARAM]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]


def fences():
    out = []

    def cb(hwnd, lp):
        cls = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, cls, 128)
        if cls.value == "DeskFenceLayer" and user32.IsWindowVisible(hwnd):
            rc = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rc))
            out.append((hwnd, rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top))
        return True

    user32.EnumWindows(ENUM(cb), 0)
    return out


def lp(x, y):
    return (y & 0xFFFF) << 16 | (x & 0xFFFF)


def main() -> int:
    fs = fences()
    if not fs:
        print("没有运行中的格子")
        return 1
    hwnd, x, y, w, h = fs[0]
    p = render.PAD
    print(f"格子 {hwnd:#x} 窗口 {w}x{h} @ ({x},{y})")
    # 窗口内坐标：卡片右边缘往里 4px、垂直中段
    cx, cy = p + (w - 2 * p) - 4, p + (h - 2 * p) // 2
    user32.PostMessageW(hwnd, 0x0201, 1, lp(cx, cy))       # LBUTTONDOWN
    time.sleep(0.08)
    for i in range(1, 7):
        user32.PostMessageW(hwnd, 0x0200, 1, lp(cx + i * 10, cy))   # MOUSEMOVE
        time.sleep(0.04)
    time.sleep(0.15)
    user32.PostMessageW(hwnd, 0x0202, 0, lp(cx + 60, cy))  # LBUTTONUP
    time.sleep(0.35)
    after = [f for f in fences() if f[0] == hwnd]
    if not after:
        print("窗口不见了")
        return 2
    _, ax, ay, aw, ah = after[0]
    dw = aw - w
    print(f"松手后 {aw}x{ah}  (宽度变化 {dw:+d}px，期望约 +60)")
    print("结果:", "OK" if 55 <= dw <= 65 else "不符合预期")
    return 0 if 55 <= dw <= 65 else 3


if __name__ == "__main__":
    sys.exit(main())
