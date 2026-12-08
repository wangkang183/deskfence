"""最小化/还原其它应用的窗口，方便在干净桌面上做交互验证。

用法：python tools/min_restore.py min|restore
句柄记录在 tools/_min_state.json，restore 时按记录还原。
"""
import ctypes
import json
import os
import sys
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [ENUM, wintypes.LPARAM]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]

STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_min_state.json")
KEEP_CLASSES = {"DeskFenceLayer", "Shell_TrayWnd", "TrayNotifyWnd", "Progman", "WorkerW"}
SKIP_EXE = {"explorer.exe"}

SW_MINIMIZE, SW_RESTORE = 6, 9


def desktop_hwnd() -> int:
    """返回系统桌面窗口（Progman），用于跳过。"""
    return user32.GetDesktopWindow()


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "min"
    if mode == "min":
        handles = []

        def cb(hwnd, lp):
            if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                return True
            cls = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(hwnd, cls, 128)
            if cls.value in KEEP_CLASSES:
                return True
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            handles.append(int(hwnd))
            return True

        user32.EnumWindows(ENUM(cb), 0)
        # 只留下有实际尺寸的主窗口，避免把工具窗口也最小化
        picked = []
        for h in handles:
            rc = wintypes.RECT()
            user32.GetWindowRect(h, ctypes.byref(rc))
            if (rc.right - rc.left) > 200 and (rc.bottom - rc.top) > 120:
                picked.append(h)
        for h in picked:
            user32.ShowWindow(h, SW_MINIMIZE)
        with open(STATE, "w", encoding="utf-8") as f:
            json.dump(picked, f)
        print(f"已最小化 {len(picked)} 个窗口")
        return 0

    if mode == "restore":
        if not os.path.exists(STATE):
            print("没有记录，无需还原")
            return 0
        with open(STATE, encoding="utf-8") as f:
            picked = json.load(f)
        n = 0
        for h in picked:
            if user32.IsWindow(h):
                user32.ShowWindow(h, SW_RESTORE)
                n += 1
        os.remove(STATE)
        print(f"已还原 {n} 个窗口")
        return 0

    print("用法: min|restore")
    return 1


if __name__ == "__main__":
    sys.exit(main())
