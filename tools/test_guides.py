"""验证对齐参考线：合成拖动让两个格子边缘对齐，检查参考线窗口出现并截图。"""
import ctypes
import os
import sys
import time
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image

from app import render
from app import winapi as W

user32, gdi32 = W.user32, W.gdi32
ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [ENUM, wintypes.LPARAM]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.GetDC.argtypes = [wintypes.HWND]
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.BitBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                         wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                            ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "guide_check.png")


def fences():
    found = []

    def cb(hwnd, lp):
        cls = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, cls, 128)
        if cls.value == "DeskFenceLayer" and user32.IsWindowVisible(hwnd):
            rc = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rc))
            found.append((hwnd, rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top))
        return True

    user32.EnumWindows(ENUM(cb), 0)
    return found


def grab(path):
    sw, sh = W.screen_size()
    screen = user32.GetDC(None)
    memdc = gdi32.CreateCompatibleDC(screen)
    hbmp = gdi32.CreateCompatibleBitmap(screen, sw, sh)
    old = gdi32.SelectObject(memdc, hbmp)
    gdi32.BitBlt(memdc, 0, 0, sw, sh, screen, 0, 0, 0x00CC0020)
    buf = ctypes.create_string_buffer(sw * sh * 4)
    bmi = ctypes.create_string_buffer(40)
    ctypes.memset(bmi, 0, 40)
    ctypes.cast(bmi, ctypes.POINTER(wintypes.DWORD))[0] = 40
    ctypes.cast(ctypes.byref(bmi, 4), ctypes.POINTER(wintypes.LONG))[0] = sw
    ctypes.cast(ctypes.byref(bmi, 8), ctypes.POINTER(wintypes.LONG))[0] = -sh
    ctypes.cast(ctypes.byref(bmi, 12), ctypes.POINTER(wintypes.WORD))[0] = 1
    ctypes.cast(ctypes.byref(bmi, 14), ctypes.POINTER(wintypes.WORD))[0] = 32
    gdi32.GetDIBits(memdc, hbmp, 0, sh, buf, bmi, 0)
    Image.frombuffer("RGB", (sw, sh), buf.raw, "raw", "BGRX", 0, 1).resize((sw // 2, sh // 2)).save(path)
    gdi32.SelectObject(memdc, old)
    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(memdc)
    user32.ReleaseDC(None, screen)


def lp(x, y):
    return (y & 0xFFFF) << 16 | (x & 0xFFFF)


def main() -> int:
    fs = fences()
    if len(fs) < 2:
        print("格子不够")
        return 1
    a, b = fs[0], fs[1]
    pad = render.PAD
    print(f"拖动 {a[0]:#x}（窗口 {a[1]},{a[2]}）去对齐 {b[0]:#x}（窗口 {b[1]},{b[2]}）")

    press = (pad + 100, pad + 19)
    user32.PostMessageW(a[0], 0x0201, 1, lp(*press))
    time.sleep(0.05)
    # 让 A 的左边缘落到 B 的左边缘右侧 6px 处 —— 应该在容差内被吸附
    target_dx = (b[1] + 6) - a[1]
    user32.PostMessageW(a[0], 0x0200, 1, lp(press[0] + target_dx, press[1]))
    time.sleep(0.25)

    guides = [f for f in fences() if f[3] <= render.px(6) or f[4] <= render.px(6)]
    print(f"参考线窗口: {[(hex(g[0]), g[3], g[4], g[1], g[2]) for g in guides]}")
    print("数量:", len(guides))
    grab(OUT)
    user32.PostMessageW(a[0], 0x0202, 0, lp(press[0] + target_dx, press[1]))
    time.sleep(0.2)
    after = [f for f in fences() if f[3] <= render.px(6) or f[4] <= render.px(6)]
    print("松手后参考线数量:", len(after))
    print("截图:", OUT)
    return 0 if guides and not after else 2


if __name__ == "__main__":
    sys.exit(main())
