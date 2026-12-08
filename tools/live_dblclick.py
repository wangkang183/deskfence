"""在运行中的实例上模拟双击某个条目，看它到底有没有被打开。

用记事本能看到的文本文件来验证——不会留下副作用。
"""
import ctypes
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import render
from app import winapi as W

user32 = W.user32
ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [ENUM, wintypes.LPARAM]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]

STATE = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "DeskFence", "data", "state.json")


def lp(x, y):
    return (y & 0xFFFF) << 16 | (x & 0xFFFF)


def fences():
    out = []

    def cb(hwnd, l):
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if cls.value == "DeskFenceLayer" and user32.IsWindowVisible(hwnd):
            rc = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rc))
            if rc.right - rc.left > 60 and rc.bottom - rc.top > 60:
                out.append((hwnd, rc.left, rc.top))
        return True

    user32.EnumWindows(ENUM(cb), 0)
    return out


def notepad_count() -> int:
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq notepad.exe", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True).stdout
    return sum(1 for x in out.splitlines() if "notepad" in x.lower())


def main() -> int:
    st = json.load(open(STATE, encoding="utf-8"))
    title = sys.argv[1] if len(sys.argv) > 1 else "文档"
    name = sys.argv[2] if len(sys.argv) > 2 else "测试信息.txt"
    f = next((x for x in st["fences"] if x["title"] == title), None)
    if f is None:
        print("找不到格子", title)
        return 1
    idx = next((i for i, p in enumerate(f["items"]) if os.path.basename(p) == name), -1)
    if idx < 0:
        print(f"「{title}」里没有 {name}")
        return 1

    wins = fences()
    win = next((w for w in wins if abs(w[1] - (f["x"] - render.PAD)) <= 2
                and abs(w[2] - (f["y"] - render.PAD)) <= 2), None)
    if win is None:
        print("没找到对应窗口")
        return 2
    hwnd, wx, wy = win

    inner = f["w"] - render.PAD_X * 2
    cols = max(1, inner // render.CELL_W)
    gx = render.PAD_X + (inner - cols * render.CELL_W) // 2
    cx = gx + (idx % cols) * render.CELL_W + render.CELL_W // 2
    cy = render.TITLE_H + render.px(6) + (idx // cols) * render.CELL_H + render.CELL_H // 2
    pad = render.PAD

    before = notepad_count()
    print(f"双击「{title}」第 {idx} 项 {name}，点击点 {(cx, cy)}，记事本 {before} 个")

    user32.PostMessageW(hwnd, 0x0201, 1, lp(pad + cx, pad + cy))   # DOWN
    time.sleep(0.03)
    user32.PostMessageW(hwnd, 0x0202, 0, lp(pad + cx, pad + cy))   # UP
    time.sleep(0.03)
    user32.PostMessageW(hwnd, 0x0203, 1, lp(pad + cx, pad + cy))   # DBLCLK
    time.sleep(0.03)
    user32.PostMessageW(hwnd, 0x0202, 0, lp(pad + cx, pad + cy))   # UP
    time.sleep(2.5)

    after = notepad_count()
    print(f"双击后记事本 {after} 个 -> {'✓ 打开成功' if after > before else '✗ 没打开'}")
    return 0 if after > before else 3


if __name__ == "__main__":
    sys.exit(main())
