"""拖动闪动客观测量：发合成鼠标消息拖动格子，同时逐帧抓屏比对内容是否连续。

做法：
1. 用 PrintWindow 取一张格子内容作为参考图，采样一批不透明像素点及其颜色；
2. 向窗口投递 WM_LBUTTONDOWN / WM_MOUSEMOVE / WM_LBUTTONUP 模拟真实拖动；
3. 每一帧用 BitBlt 抓屏幕对应区域，按参考点采样，算「匹配率」；
   匹配率骤降 = 该帧格子没画出来（闪动）。
"""
import ctypes
import os
import sys
import time
from ctypes import wintypes

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
user32.GetDC.restype = wintypes.HDC
user32.GetDC.argtypes = [wintypes.HWND]
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.BitBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                         wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                            ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]

WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MOUSEMOVE = 0x0201, 0x0202, 0x0200
MK_LBUTTON = 0x0001
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def make_lparam(x: int, y: int) -> int:
    return (y & 0xFFFF) << 16 | (x & 0xFFFF)


def find_fence() -> int | None:
    found = []

    def cb(hwnd, lp):
        buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, buf, 128)
        if buf.value == "DeskFenceLayer" and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return found[0] if found else None


def grab(x: int, y: int, w: int, h: int) -> np.ndarray:
    """抓屏幕上 (x,y,w,h) 区域，返回 (h,w,3) 的 RGB 数组。"""
    screen = user32.GetDC(None)
    memdc = gdi32.CreateCompatibleDC(screen)
    hbmp = gdi32.CreateCompatibleBitmap(screen, w, h)
    old = gdi32.SelectObject(memdc, hbmp)
    gdi32.BitBlt(memdc, 0, 0, w, h, screen, x, y, 0x00CC0020)  # SRCCOPY
    buf = ctypes.create_string_buffer(w * h * 4)
    bmi = ctypes.create_string_buffer(40)
    ctypes.memset(bmi, 0, 40)
    ctypes.cast(bmi, ctypes.POINTER(wintypes.DWORD))[0] = 40
    ctypes.cast(ctypes.byref(bmi, 4), ctypes.POINTER(wintypes.LONG))[0] = w
    ctypes.cast(ctypes.byref(bmi, 8), ctypes.POINTER(wintypes.LONG))[0] = -h
    ctypes.cast(ctypes.byref(bmi, 12), ctypes.POINTER(wintypes.WORD))[0] = 1
    ctypes.cast(ctypes.byref(bmi, 14), ctypes.POINTER(wintypes.WORD))[0] = 32
    gdi32.GetDIBits(memdc, hbmp, 0, h, buf, bmi, 0)
    arr = np.frombuffer(buf.raw, dtype=np.uint8).reshape(h, w, 4)[:, :, [2, 1, 0]].copy()
    gdi32.SelectObject(memdc, old)
    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(memdc)
    user32.ReleaseDC(None, screen)
    return arr


def reference(hwnd: int, w: int, h: int):
    """PrintWindow 取参考图，只在完全不透明的内部区域采样。"""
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
    arr = np.frombuffer(buf.raw, dtype=np.uint8).reshape(h, w, 4)
    gdi32.SelectObject(memdc, old)
    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(memdc)
    user32.ReleaseDC(None, screen)
    # 打印出来的 alpha 可能是 0（不反映真实），改为按亮度判断：选卡片内部暗色区域
    rgb = arr[:, :, [2, 1, 0]].astype(np.int16)
    pad = 30
    ys = range(pad, h - pad, 14)
    xs = range(pad, w - pad, 14)
    pts = []
    for y in ys:
        for x in xs:
            pts.append((x, y, rgb[y, x]))
    return pts


def main() -> int:
    hwnd = find_fence()
    if not hwnd:
        print("没找到格子窗口")
        return 1
    rc = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rc))
    x0, y0, w, h = rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top
    print(f"hwnd={hwnd:#x} rect=({x0},{y0},{w},{h})")
    pts = reference(hwnd, w, h)
    print(f"采样点 {len(pts)} 个")

    def measure() -> float:
        rc2 = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rc2))
        img = grab(rc2.left, rc2.top, w, h)
        ok = 0
        for (px, py, col) in pts:
            if py < img.shape[0] and px < img.shape[1]:
                d = np.abs(img[py, px].astype(np.int16) - col)
                if d.max() <= 12:
                    ok += 1
        return ok / max(1, len(pts))

    # 先在原地测一帧，确认参考有效
    base = measure()
    print(f"静止帧匹配率 {base:.3f}")
    if base < 0.6:
        print("参考采样不可靠（可能被别的窗口遮挡），请先置顶格子")
        return 2

    # 合成拖动：按在标题栏内部（窗口矩形含阴影留白，要加上 PAD 才落在卡片上）
    from app import render
    pad = render.PAD
    sx, sy = pad + 80, pad + 19
    print(f"按下点(窗口内) ({sx},{sy}) -> 卡片内 ({sx - pad},{sy - pad})，标题栏高 {render.TITLE_H}")
    before = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(before))
    # 依据屏幕剩余空间选方向，保证拖动过程中格子始终完整可见（否则抓屏会抓到屏外）
    sw = user32.GetSystemMetrics(0)
    sh = user32.GetSystemMetrics(1)
    usable_bottom = sh - 56  # 留出任务栏
    room_right = sw - (before.left + w) - 12
    room_left = before.left - 12
    room_down = usable_bottom - (before.top + h) - 12
    room_up = before.top - 12
    total_x = min(200, room_right) if room_right >= 80 else -min(200, room_left)
    total_y = min(120, room_down) if room_down >= 50 else -min(120, room_up)
    print(f"可用空间: 右{room_right} 左{room_left} 下{room_down} 上{room_up} "
          f"→ 拖动方向 dx={total_x} dy={total_y}")
    user32.PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, make_lparam(sx, sy))
    time.sleep(0.02)
    ratios = []
    steps = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    interval = float(sys.argv[2]) if len(sys.argv) > 2 else 0.012
    print(f"参数: steps={steps} interval={interval * 1000:.1f}ms")
    for k in range(1, steps + 1):
        user32.PostMessageW(hwnd, WM_MOUSEMOVE, MK_LBUTTON,
                            make_lparam(sx + total_x * k // steps, sy + total_y * k // steps))
        time.sleep(interval)
        ratios.append(measure())
    user32.PostMessageW(hwnd, WM_LBUTTONUP, 0,
                        make_lparam(sx + total_x, sy + total_y))
    time.sleep(0.05)
    after = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(after))
    dx = after.left - before.left
    dy = after.top - before.top
    print(f"窗口位移 dx={dx} dy={dy}（期望约 {steps * 5},{steps * 2}）")

    arr = np.array(ratios)
    print(f"帧数 {len(arr)}  min={arr.min():.3f} mean={arr.mean():.3f}")
    print(f"<0.90 的帧数: {(arr < 0.90).sum()}   <0.60 的帧数: {(arr < 0.60).sum()}")
    print("逐帧:", " ".join(f"{v:.2f}" for v in arr))
    if abs(dx) < 10 and abs(dy) < 10:
        print("失败：窗口没有真正移动，本次测量无效")
        return 4
    return 0 if (arr < 0.6).sum() == 0 else 3


if __name__ == "__main__":
    sys.exit(main())
