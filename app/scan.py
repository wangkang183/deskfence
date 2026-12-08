"""桌面扫描：列出用户桌面 + 公共桌面的真实文件。"""
from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from dataclasses import dataclass

shell32 = ctypes.WinDLL("shell32", use_last_error=True)
shell32.SHGetFolderPathW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.HANDLE,
                                     wintypes.DWORD, wintypes.LPWSTR]

CSIDL_DESKTOPDIRECTORY = 0x0010
CSIDL_COMMON_DESKTOPDIRECTORY = 0x0019

_SKIP_NAMES = {"desktop.ini", "thumbs.db", ".ds_store"}


def _folder(csidl: int) -> str | None:
    buf = ctypes.create_unicode_buffer(512)
    if shell32.SHGetFolderPathW(None, csidl, None, 0, buf) != 0:
        return None
    return buf.value or None


def desktop_dirs() -> list[str]:
    out = []
    for csidl in (CSIDL_DESKTOPDIRECTORY, CSIDL_COMMON_DESKTOPDIRECTORY):
        p = _folder(csidl)
        if p and os.path.isdir(p) and p not in out:
            out.append(p)
    if not out:
        home = os.environ.get("USERPROFILE") or os.path.expanduser("~")
        d = os.path.join(home, "Desktop")
        if os.path.isdir(d):
            out.append(d)
    return out


@dataclass(frozen=True)
class Entry:
    path: str
    name: str
    is_dir: bool
    mtime: float
    size: int


def scan() -> list[Entry]:
    out: list[Entry] = []
    seen: set[str] = set()
    for d in desktop_dirs():
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            if n.lower() in _SKIP_NAMES or n.startswith("."):
                continue
            p = os.path.join(d, n)
            if p in seen:
                continue
            try:
                st = os.stat(p)
            except OSError:
                continue
            seen.add(p)
            out.append(Entry(path=p, name=n, is_dir=os.path.isdir(p),
                             mtime=st.st_mtime, size=st.st_size))
    out.sort(key=lambda e: (not e.is_dir, e.name.lower()))
    return out


def primary_desktop() -> str | None:
    dirs = desktop_dirs()
    return dirs[0] if dirs else None
