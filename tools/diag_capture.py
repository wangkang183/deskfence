"""诊断：用 PrintWindow 抓取指定窗口自身内容（不受遮挡影响），存成 PNG。"""
import ctypes
import os
import sys
from ctypes import wintypes

from PIL import Image

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetDC.restype = wintypes.HDC
user32.GetDC.argtypes = [wintypes.HWND]
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.GetBitmapBits.argtypes = [wintypes.HBITMAP, wintypes.LONG, ctypes.c_void_p]


class BITMAP(ctypes.Structure):
    _fields_ = [("bmType", wintypes.LONG), ("bmWidth", wintypes.LONG), ("bmHeight", wintypes.LONG),
                ("bmWidthBytes", wintypes.LONG), ("bmPlanes", wintypes.WORD),
                ("bmBitsPixel", wintypes.WORD), ("bmBits", ctypes.c_void_p)]


def capture(hwnd: int, path: str) -> None:
    rc = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rc))
    w, h = rc.right - rc.left, rc.bottom - rc.top
    screen = user32.GetDC(None)
    memdc = gdi32.CreateCompatibleDC(screen)
    hbmp = gdi32.CreateCompatibleBitmap(screen, w, h)
    old = gdi32.SelectObject(memdc, hbmp)
    ok = user32.PrintWindow(hwnd, memdc, 2)  # PW_RENDERFULLCONTENT
    bmi = ctypes.create_string_buffer(40)
    ctypes.memset(bmi, 0, 40)
    ctypes.cast(bmi, ctypes.POINTER(wintypes.DWORD))[0] = 40
    ctypes.cast(ctypes.byref(bmi, 4), ctypes.POINTER(wintypes.LONG))[0] = w
    ctypes.cast(ctypes.byref(bmi, 8), ctypes.POINTER(wintypes.LONG))[0] = -h
    ctypes.cast(ctypes.byref(bmi, 12), ctypes.POINTER(wintypes.WORD))[0] = 1
    ctypes.cast(ctypes.byref(bmi, 14), ctypes.POINTER(wintypes.WORD))[0] = 32
    bits = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    gdi32.GetDIBits(memdc, hbmp, 0, h, bits, bmi, 0)
    img = Image.frombuffer("RGBA", (w, h), bits.raw, "raw", "BGRA", 0, 1).copy()
    img.save(path)
    gdi32.SelectObject(memdc, old)
    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(memdc)
    user32.ReleaseDC(None, screen)
    print(f"hwnd={hwnd:#x} size={w}x{h} printwindow={ok} -> {path}")


if __name__ == "__main__":
    out_dir = os.path.dirname(os.path.abspath(__file__))
    for i, arg in enumerate(sys.argv[1:]):
        hwnd = int(arg, 0)
        capture(hwnd, os.path.join(out_dir, f"cap_{hwnd & 0xffffff:x}.png"))
