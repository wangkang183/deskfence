"""对运行中的实例发真实鼠标消息：把一个条目从 A 格子拖到 B 格子，验证真的移动了。"""
import ctypes
import json
import os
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

TARGET = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "DeskFence")
STATE = os.path.join(TARGET, "data", "state.json")


def state():
    with open(STATE, encoding="utf-8") as f:
        return json.load(f)


def fences_by_rect():
    out = []

    def cb(hwnd, lp):
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if cls.value == "DeskFenceLayer" and user32.IsWindowVisible(hwnd):
            rc = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rc))
            if rc.right - rc.left > 60 and rc.bottom - rc.top > 60:
                out.append((hwnd, rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top))
        return True

    user32.EnumWindows(ENUM(cb), 0)
    return out


def lp(x, y):
    return (y & 0xFFFF) << 16 | (x & 0xFFFF)


def main() -> int:
    st = state()
    src_title = sys.argv[1] if len(sys.argv) > 1 else "中转站"
    dst_title = sys.argv[2] if len(sys.argv) > 2 else None
    src_i = next((i for i, f in enumerate(st["fences"]) if f["title"] == src_title), 0)
    src_f = st["fences"][src_i]
    if dst_title:
        dst_f = next(f for f in st["fences"] if f["title"] == dst_title)
    else:
        dst_f = st["fences"][(src_i + 1) % len(st["fences"])]
    if not src_f["items"]:
        print("源格子是空的")
        return 1
    want = sys.argv[3] if len(sys.argv) > 3 else ""
    path = next((p for p in src_f["items"] if os.path.basename(p) == want), src_f["items"][0])
    print(f"拖拽 {os.path.basename(path)}: {src_f['title']} -> {dst_f['title']}")

    wins = fences_by_rect()
    win = next((w for w in wins if abs(w[1] - (src_f["x"] - render.PAD)) <= 2
                and abs(w[2] - (src_f["y"] - render.PAD)) <= 2), None)
    if win is None:
        print("没找到源格子的窗口")
        return 2
    hwnd, wx, wy, ww, wh = win

    # 第一个格子的中心（卡片坐标）+ PAD = 客户端坐标
    grid_x = (render.PAD_X + (src_f["w"] - render.PAD_X * 2 - render.view_cols(src_f["w"]) * render.CELL_W) // 2) if False else None
    inner = src_f["w"] - render.PAD_X * 2
    cols = max(1, inner // render.CELL_W)
    gx = render.PAD_X + (inner - cols * render.CELL_W) // 2
    cy = render.TITLE_H + render.px(6) + render.CELL_H // 2
    cx = gx + render.CELL_W // 2
    pad = render.PAD

    # 目标：另一个格子中间偏上
    sx = dst_f["x"] + dst_f["w"] // 2
    sy = dst_f["y"] + 120
    tx = sx - wx
    ty = sy - wy

    user32.PostMessageW(hwnd, 0x0201, 1, lp(pad + cx, pad + (cy - render.TITLE_H - render.px(6)) + render.TITLE_H + render.px(6)))
    time.sleep(0.08)
    user32.PostMessageW(hwnd, 0x0200, 1, lp(pad + cx + 30, pad + cy + 30))
    time.sleep(0.06)
    user32.PostMessageW(hwnd, 0x0200, 1, lp(tx, ty))
    time.sleep(0.10)
    user32.PostMessageW(hwnd, 0x0202, 0, lp(tx, ty))
    time.sleep(0.5)

    st2 = state()
    in_dst = any(path in f["items"] for f in st2["fences"] if f["title"] == dst_f["title"])
    in_src = any(path in f["items"] for f in st2["fences"] if f["title"] == src_f["title"])
    print(f"松手后: 在「{dst_f['title']}」={in_dst} / 还在「{src_f['title']}」={in_src}")
    return 0 if in_dst and not in_src else 3


if __name__ == "__main__":
    sys.exit(main())
