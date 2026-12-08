"""验证外部拖放：往格子窗口发一条真实的 WM_DROPFILES（带真实 HDROP）。

这条路径就是资源管理器/桌面把文件拖进格子时走的路径（WS_EX_ACCEPTFILES），
不依赖 OLE，所以可以完全确定性地测。
"""
import ctypes
import os
import sys
import time
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import winapi as W

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.GlobalAlloc.restype = ctypes.c_void_p
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
kernel32.GlobalFree.argtypes = [ctypes.c_void_p]

GMEM_MOVEABLE = 0x0002
ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
W.user32.EnumWindows.argtypes = [ENUMPROC, wintypes.LPARAM]
W.user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
W.user32.IsWindowVisible.argtypes = [wintypes.HWND]
W.user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]


class DROPFILES(ctypes.Structure):
    _fields_ = [("pFiles", wintypes.DWORD), ("pt", wintypes.POINT),
                ("fNC", wintypes.BOOL), ("fWide", wintypes.BOOL)]


def make_hdrop(paths: list[str]) -> int:
    payload = "".join(p + "\0" for p in paths) + "\0"
    data = payload.encode("utf-16-le")
    hglobal = kernel32.GlobalAlloc(GMEM_MOVEABLE, ctypes.sizeof(DROPFILES) + len(data))
    ptr = kernel32.GlobalLock(hglobal)
    head = DROPFILES()
    head.pFiles = ctypes.sizeof(DROPFILES)
    head.fWide = True
    ctypes.memmove(ptr, ctypes.byref(head), ctypes.sizeof(DROPFILES))
    ctypes.memmove(ptr + ctypes.sizeof(DROPFILES), data, len(data))
    kernel32.GlobalUnlock(hglobal)
    return hglobal


def fences() -> list[int]:
    found = []

    def cb(hwnd, lp):
        buf = ctypes.create_unicode_buffer(128)
        W.user32.GetClassNameW(hwnd, buf, 128)
        if buf.value == "DeskFenceLayer" and W.user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    W.user32.EnumWindows(ENUMPROC(cb), 0)
    return found


def main() -> int:
    targets = fences()
    if not targets:
        print("没有运行中的格子窗口")
        return 1
    print(f"找到 {len(targets)} 个格子窗口")

    probe = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "DeskFence", "桌格.exe")
    if not os.path.exists(probe):
        probe = sys.executable
    print("投递文件:", probe)

    # 先按记录顺序找「中转站」（最后一个窗口一般是它），直接打给第一个也行
    hwnd = targets[0]
    hdrop = make_hdrop([probe])
    W.user32.PostMessageW(hwnd, W.WM_DROPFILES, hdrop, 0)
    print(f"已向 {hwnd:#x} 投递 WM_DROPFILES")
    time.sleep(0.6)

    # DragFinish 由接收方调用；如果没人收就自己释放，防止泄漏
    kernel32.GlobalFree(hdrop)
    return 0


if __name__ == "__main__":
    sys.exit(main())
