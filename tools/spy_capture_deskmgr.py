"""抓 DeskGo 全屏层内容 + 检查桌面图标层可见性，判断它是「自己画壁纸」还是「有透明」."""
import ctypes
import os
from ctypes import wintypes

from PIL import Image

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

HERE = os.path.dirname(os.path.abspath(__file__))

ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [ENUMPROC, wintypes.LPARAM]
user32.EnumChildWindows.argtypes = [wintypes.HWND, ENUMPROC, wintypes.LPARAM]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetDC.restype = wintypes.HDC
user32.GetDC.argtypes = [wintypes.HWND]
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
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

skin = [None]


def walk(hwnd):
    cls = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, cls, 128)
    if cls.value == "TXMiniSkin" and skin[0] is None:
        skin[0] = hwnd
    user32.EnumChildWindows(hwnd, ENUMPROC(lambda h, l: (walk(h), True)[1]), 0)


user32.EnumWindows(ENUMPROC(lambda h, l: (walk(h), True)[1]), 0)
hwnd = skin[0]
if not hwnd:
    raise SystemExit("没找到 TXMiniSkin 窗口")
rc = wintypes.RECT()
user32.GetWindowRect(hwnd, ctypes.byref(rc))
w, h = rc.right - rc.left, rc.bottom - rc.top
print(f"TXMiniSkin hwnd={hwnd:#x} rect=({rc.left},{rc.top},{w},{h})")

# 1) PrintWindow：窗口自己画的内容
screen = user32.GetDC(None)
memdc = gdi32.CreateCompatibleDC(screen)
hbmp = gdi32.CreateCompatibleBitmap(screen, w, h)
old = gdi32.SelectObject(memdc, hbmp)
user32.PrintWindow(hwnd, memdc, 2)
buf = ctypes.create_string_buffer(w * h * 4)
bmi = ctypes.create_string_buffer(40)
ctypes.memset(bmi, 0, 40)
ctypes.cast(bmi, ctypes.POINTER(wintypes.DWORD))[0] = 40
ctypes.cast(ctypes.byref(bmi, 4), ctypes.POINTER(wintypes.LONG))[0] = w
ctypes.cast(ctypes.byref(bmi, 8), ctypes.POINTER(wintypes.LONG))[0] = -h
ctypes.cast(ctypes.byref(bmi, 12), ctypes.POINTER(wintypes.WORD))[0] = 1
ctypes.cast(ctypes.byref(bmi, 14), ctypes.POINTER(wintypes.WORD))[0] = 32
gdi32.GetDIBits(memdc, hbmp, 0, h, buf, bmi, 0)
img = Image.frombuffer("RGBA", (w, h), buf.raw, "raw", "BGRA", 0, 1).copy()
out = os.path.join(HERE, "spy_deskmgr_content.png")
img.convert("RGB").resize((w // 3, h // 3)).save(out)
print("PrintWindow 内容 →", out)

# 2) 同一时刻抓屏幕，比较两张图在空白区的像素（判断窗口是否自己画了壁纸）
memdc2 = gdi32.CreateCompatibleDC(screen)
hbmp2 = gdi32.CreateCompatibleBitmap(screen, w, h)
old2 = gdi32.SelectObject(memdc2, hbmp2)
gdi32.BitBlt(memdc2, 0, 0, w, h, screen, rc.left, rc.top, 0x00CC0020)
buf2 = ctypes.create_string_buffer(w * h * 4)
gdi32.GetDIBits(memdc2, hbmp2, 0, h, buf2, bmi, 0)
shot = Image.frombuffer("RGBA", (w, h), buf2.raw, "raw", "BGRA", 0, 1).copy()
shot.convert("RGB").resize((w // 3, h // 3)).save(os.path.join(HERE, "spy_deskmgr_screen.png"))

for pt in ((1500, 700), (200, 300), (1200, 1300)):
    if pt[0] < w and pt[1] < h:
        a = img.getpixel(pt)
        b = shot.getpixel(pt)
        print(f"  点{pt}: PrintWindow={a[:3]} 屏幕={b[:3]} 一致={a[:3] == b[:3]}")

# 3) 桌面图标层可见性
progman = user32.FindWindowW("Progman", None)
dv = user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
print(f"Progman={progman:#x} SHELLDLL_DefView={dv:#x} 可见={bool(dv and user32.IsWindowVisible(dv))}")
if dv:
    r2 = wintypes.RECT()
    user32.GetWindowRect(dv, ctypes.byref(r2))
    print(f"  DefView rect=({r2.left},{r2.top},{r2.right - r2.left},{r2.bottom - r2.top})")

gdi32.SelectObject(memdc, old)
gdi32.SelectObject(memdc2, old2)
for b in (hbmp, hbmp2):
    gdi32.DeleteObject(b)
gdi32.DeleteDC(memdc)
gdi32.DeleteDC(memdc2)
user32.ReleaseDC(None, screen)
