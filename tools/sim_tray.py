"""模拟点击托盘图标（左键/右键），用于验证托盘菜单。"""
import ctypes
import sys
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]

WM_TRAY = 0x8000 + 1
WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205

mode = sys.argv[1] if len(sys.argv) > 1 else "right"
found = []


def cb(hwnd, lp):
    buf = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, buf, 128)
    if buf.value == "DeskFenceTrayWnd":
        found.append(hwnd)
    return True


user32.EnumWindows(WNDENUMPROC(cb), 0)
if not found:
    print("没找到托盘窗口（桌格没在运行？）")
    sys.exit(1)
msg = WM_RBUTTONUP if mode == "right" else WM_LBUTTONUP
for hwnd in found:
    user32.PostMessageW(hwnd, WM_TRAY, 0, msg)
print(f"已向 {len(found)} 个托盘窗口投递 {'右键' if mode == 'right' else '左键'} 消息")
