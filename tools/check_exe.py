"""启动打包好的 exe，测量从点击到格子出现的时间，并检查数据目录落在哪里。"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [ENUMPROC, wintypes.LPARAM]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]


def count_fences() -> int:
    n = []

    def cb(hwnd, lp):
        buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, buf, 128)
        if buf.value == "DeskFenceLayer" and user32.IsWindowVisible(hwnd):
            n.append(hwnd)
        return True

    user32.EnumWindows(ENUMPROC(cb), 0)
    return len(n)


def main() -> int:
    exe = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "dist/DeskFence.exe")
    if not os.path.exists(exe):
        print("找不到 exe:", exe)
        return 1
    print(f"启动 {exe}  ({os.path.getsize(exe) / 1024 / 1024:.1f} MB)")
    print("启动前可见格子数:", count_fences())
    t0 = time.perf_counter()
    proc = subprocess.Popen([exe])
    first = None
    for _ in range(300):
        n = count_fences()
        if n and first is None:
            first = time.perf_counter() - t0
            print(f"  首次出现格子: {first:.2f}s ({n} 个)")
        if n >= 4:
            break
        time.sleep(0.05)
    total = time.perf_counter() - t0
    print(f"  4 个格子就绪: {total:.2f}s   pid={proc.pid}  仍在运行={proc.poll() is None}")
    time.sleep(1.0)
    base = os.path.dirname(exe)
    for name in ("data",):
        p = os.path.join(base, name)
        print(f"  {p} 存在={os.path.isdir(p)}",
              os.listdir(p) if os.path.isdir(p) else "")
    return 0 if proc.poll() is None else 2


if __name__ == "__main__":
    sys.exit(main())
