"""实测"已经在跑时再点一次快捷方式"：抓两张图，看格子有没有冒到最前。"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image

from app import winapi as W

user32, gdi32 = W.user32, W.gdi32
ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [ENUM, wintypes.LPARAM]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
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

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "preview")


def grab(path, scale=2):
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
    img = Image.frombuffer("RGB", (sw, sh), buf.raw, "raw", "BGRX", 0, 1)
    img.resize((sw // scale, sh // scale), Image.LANCZOS).save(path)
    gdi32.SelectObject(memdc, old)
    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(memdc)
    user32.ReleaseDC(None, screen)


def fences():
    out = []

    def cb(hwnd, lp):
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if cls.value == "DeskFenceLayer" and user32.IsWindowVisible(hwnd):
            out.append(bool(user32.GetWindowLongW(hwnd, -20) & 0x8))
        return True

    user32.EnumWindows(ENUM(cb), 0)
    return out


def main() -> int:
    lnk = os.path.join(os.environ["USERPROFILE"], "Desktop", "桌格.lnk")
    print("点击前 topmost:", fences())
    subprocess.Popen(["cmd", "/c", "start", "", lnk], shell=False)
    time.sleep(0.55)
    top = fences()
    print("点击后 0.55s topmost:", top)
    grab(os.path.join(OUT, "peek_clicked.png"))
    time.sleep(2.4)
    print("2.4s 后 topmost:", fences())
    grab(os.path.join(OUT, "peek_after.png"))
    return 0 if any(top) else 2


if __name__ == "__main__":
    sys.exit(main())
