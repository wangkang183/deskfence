"""诊断：为什么有些快捷方式在桌格里双击打不开。

对比几种启动方式的真实效果（是否真的产生了进程），而不是只看返回值。
"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import winapi as W

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)


class SEI(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND),
        ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
        ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
        ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
        ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR),
        ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
        ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE),
    ]


shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SEI)]
shell32.ShellExecuteExW.restype = wintypes.BOOL

TARGETS = [
    # 用法: python tools/diag_open.py <快捷方式路径> <进程名>   （可重复多组）
]


def _targets_from_args() -> list[tuple[str, str, str]]:
    """用法: python tools/diag_open.py <快捷方式1.lnk> <进程名1> [<快捷方式2.lnk> <进程名2> ...]"""
    args = sys.argv[1:]
    out = []
    for i in range(0, len(args) - 1, 2):
        lnk, exe = args[i], args[i + 1]
        out.append((os.path.splitext(os.path.basename(lnk))[0], lnk, exe))
    if not out:
        print("用法: python tools/diag_open.py <快捷方式.lnk> <进程名>")
        print("例:   python tools/diag_open.py \"%USERPROFILE%\\Desktop\\某软件.lnk\" 某软件.exe")
    return out


def count(exe: str) -> int:
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe}", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True).stdout
    return sum(1 for line in out.splitlines() if exe.lower() in line.lower())


def shell_ex(lnk: str) -> tuple[bool, int]:
    sei = SEI()
    sei.cbSize = ctypes.sizeof(SEI)
    sei.fMask = 0x00000040 | 0x00000080      # NOCLOSEPROCESS | NOASYNC
    sei.lpVerb = "open"
    sei.lpFile = lnk
    sei.nShow = 1
    r = shell32.ShellExecuteExW(ctypes.byref(sei))
    return bool(r), int(sei.hProcess or 0)


def main() -> int:
    for name, lnk, exe in _targets_from_args():
        print(f"\n=== {name} ===")
        print(f"  快捷方式: {lnk}  存在={os.path.exists(lnk)}")
        print(f"  起始进程数: {count(exe)}")

        before = count(exe)
        ok = W.shell_open(lnk)
        time.sleep(4)
        after = count(exe)
        print(f"  ① ShellExecuteW(open, lnk) -> {ok}；进程 {before} -> {after}"
              f" {'✓ 起来了' if after > before else '✗ 没起来'}")

        if after == before:
            ok2, hp = shell_ex(lnk)
            time.sleep(4)
            after2 = count(exe)
            print(f"  ② ShellExecuteExW(NOCLOSEPROCESS) -> {ok2}, hProcess={hp}；"
                  f"进程 {after} -> {after2} {'✓ 起来了' if after2 > after else '✗ 没起来'}")
            if hp:
                code = wintypes.DWORD()
                kernel32.GetExitCodeProcess(wintypes.HANDLE(hp), ctypes.byref(code))
                print(f"     被启动进程退出码: {code.value}")
                kernel32.CloseHandle(wintypes.HANDLE(hp))
    return 0


if __name__ == "__main__":
    sys.exit(main())
