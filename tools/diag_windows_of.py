"""看看这几个"双击打不开"的程序到底有没有窗口、窗口是不是可见的。"""
import ctypes
import re
import subprocess
from ctypes import wintypes

user32 = ctypes.WinDLL("user32")
ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [ENUM, wintypes.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]

NAMES = ["HiFox.exe", "熊猫上网.exe"]


def pids_for(name: str) -> set[int]:
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True).stdout
    return {int(m.group(1)) for m in re.finditer(r'"[^"]*","(\d+)"', out)}


def main() -> None:
    pids = set()
    for n in NAMES:
        p = pids_for(n)
        print(f"{n}: {sorted(p) or '未运行'}")
        pids |= p
    if not pids:
        return
    found = []

    def cb(h, l):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value in pids:
            cls = ctypes.create_unicode_buffer(80)
            user32.GetClassNameW(h, cls, 80)
            title = ctypes.create_unicode_buffer(160)
            user32.GetWindowTextW(h, title, 160)
            style = user32.GetWindowLongW(h, -16)
            found.append((pid.value, cls.value, title.value[:36],
                          bool(user32.IsWindowVisible(h)), hex(style & 0xFFFFFFFF)))
        return True

    user32.EnumWindows(ENUM(cb), 0)
    print("窗口:", len(found))
    for row in found:
        print("  pid=%-6d cls=%-28s vis=%-5s style=%-10s title=%s"
              % (row[0], row[1], row[3], row[4], row[2]))


if __name__ == "__main__":
    main()
