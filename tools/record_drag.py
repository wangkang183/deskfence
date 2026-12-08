"""录屏式拖动测量：后台连续抓帧，配合同步的真实鼠标拖动，逐帧判断格子是否缺失。

用法：
  python tools/record_drag.py <x1> <y1> <x2> <y2> <seconds> [fps]

输出：
  - 逐帧「暗像素占比 + 暗像素质心 + 窗口矩形」
  - 异常帧（暗像素骤降 / 质心跳变）单独存图
  - 最后打印汇总
"""
import ctypes
import os
import sys
import time
from ctypes import wintypes

import numpy as np
from PIL import Image

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

user32.GetDC.restype = wintypes.HDC
user32.GetDC.argtypes = [wintypes.HWND]
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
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
gdi32.CreateRectRgn.restype = wintypes.HRGN
gdi32.CreateRectRgn.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]

ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [ENUMPROC, wintypes.LPARAM]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wintypes.HWND]

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rec")


def find_fence(drag_x: int = -1, drag_y: int = -1) -> int | None:
    if drag_x >= 0:
        user32.WindowFromPoint.restype = wintypes.HWND
        user32.WindowFromPoint.argtypes = [wintypes.POINT]
        user32.GetAncestor.restype = wintypes.HWND
        user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        hwnd = user32.WindowFromPoint(wintypes.POINT(drag_x, drag_y))
        if hwnd:
            root = user32.GetAncestor(hwnd, 2)  # GA_ROOT
            buf = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(root, buf, 128)
            if buf.value == "DeskFenceLayer":
                return root
    found = []

    def cb(hwnd, lp):
        buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, buf, 128)
        if buf.value == "DeskFenceLayer" and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(ENUMPROC(cb), 0)
    return found[0] if found else None


def main() -> int:
    x1, y1, x2, y2 = (int(v) for v in sys.argv[1:5])
    seconds = float(sys.argv[5]) if len(sys.argv) > 5 else 6.0
    fps = float(sys.argv[6]) if len(sys.argv) > 6 else 40.0
    drag_x = int(sys.argv[7]) if len(sys.argv) > 7 else -1
    drag_y = int(sys.argv[8]) if len(sys.argv) > 8 else -1
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))

    hwnd = find_fence(drag_x, drag_y)
    if hwnd:
        rc0 = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rc0))
        print(f"跟踪窗口 {hwnd:#x} 初始矩形=({rc0.left},{rc0.top},"
              f"{rc0.right - rc0.left},{rc0.bottom - rc0.top})", flush=True)
    w, h = x2 - x1, y2 - y1
    screen = user32.GetDC(None)
    memdc = gdi32.CreateCompatibleDC(screen)
    hbmp = gdi32.CreateCompatibleBitmap(screen, w, h)
    old = gdi32.SelectObject(memdc, hbmp)
    bmi = ctypes.create_string_buffer(40)
    ctypes.memset(bmi, 0, 40)
    ctypes.cast(bmi, ctypes.POINTER(wintypes.DWORD))[0] = 40
    ctypes.cast(ctypes.byref(bmi, 4), ctypes.POINTER(wintypes.LONG))[0] = w
    ctypes.cast(ctypes.byref(bmi, 8), ctypes.POINTER(wintypes.LONG))[0] = -h
    ctypes.cast(ctypes.byref(bmi, 12), ctypes.POINTER(wintypes.WORD))[0] = 1
    ctypes.cast(ctypes.byref(bmi, 14), ctypes.POINTER(wintypes.WORD))[0] = 32
    buf = ctypes.create_string_buffer(w * h * 4)

    rows = []
    frames = {}
    t0 = time.perf_counter()
    interval = 1.0 / fps
    n = 0
    while time.perf_counter() - t0 < seconds:
        ts = time.perf_counter() - t0
        gdi32.BitBlt(memdc, 0, 0, w, h, screen, x1, y1, 0x00CC0020)
        gdi32.GetDIBits(memdc, hbmp, 0, h, buf, bmi, 0)
        arr = np.frombuffer(buf.raw, dtype=np.uint8).reshape(h, w, 4)
        bgr = arr[:, :, :3].astype(np.int32)   # 必须 int32：int16 会溢出
        lum = (bgr[:, :, 0] * 114 + bgr[:, :, 1] * 587 + bgr[:, :, 2] * 299) // 1000
        dark = lum < 60
        rect = None
        inside = -1.0
        if hwnd:
            rc = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rc))
            rect = (rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top)
            # 只看「窗口当前矩形」内部：卡片正常绘制时这里应该是深色卡片
            rx0 = max(0, rc.left - x1 + 26)
            ry0 = max(0, rc.top - y1 + 26)
            rx1 = min(w, rc.right - x1 - 26)
            ry1 = min(h, rc.bottom - y1 - 26)
            if rx1 > rx0 and ry1 > ry0:
                inside = float(dark[ry0:ry1, rx0:rx1].mean())
        frac = float(dark.mean())
        if dark.any():
            ys, xs = np.nonzero(dark)
            cy, cx = float(ys.mean()), float(xs.mean())
        else:
            cy = cx = -1.0
        rows.append((ts, frac, inside, cx, cy, rect))
        n += 1
        if n % 4 == 0:
            frames[n] = arr[:, :, :3].copy()
        sleep_left = interval - (time.perf_counter() - t0 - ts)
        if sleep_left > 0:
            time.sleep(sleep_left)

    gdi32.SelectObject(memdc, old)
    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(memdc)
    user32.ReleaseDC(None, screen)

    print(f"抓帧 {len(rows)} 帧，区域=({x1},{y1})-({x2},{y2}) 帧率≈{fps}")
    fracs = np.array([r[1] for r in rows])
    inside = np.array([r[2] for r in rows])
    print(f"整区暗占比 mean={fracs.mean():.3f}   窗口矩形内暗占比 "
          f"min={inside.min():.3f} mean={inside.mean():.3f}")
    print("时间(ms) 整区 矩形内 质心x 质心y  窗口矩形")
    bad = 0
    moved = []
    for ts, frac, ins, cx, cy, rect in rows:
        flag = ""
        if ins >= 0 and ins < 0.75:
            flag = "  <-- 矩形内大面积不是卡片（疑似闪/滞后）"
            bad += 1
        print(f"{ts * 1000:7.0f}  {frac:5.3f} {ins:5.3f}  {cx:6.1f} {cy:6.1f}  {rect}{flag}")
        if rect:
            moved.append(rect[0])
    if moved:
        print(f"窗口 x 轨迹: {moved[0]} → {moved[-1]}（单调递增={all(b >= a for a, b in zip(moved, moved[1:]))}）")
    print(f"疑似闪帧: {bad}/{len(rows)}")
    # 存几帧给肉眼核对
    for k, arr in list(frames.items())[:3]:
        Image.fromarray(arr[:, :, ::-1]).save(os.path.join(OUT, f"f{k:03d}.png"))
    print("样帧 →", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
