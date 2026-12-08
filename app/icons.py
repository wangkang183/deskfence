"""文件图标提取（Shell 系统图标列表）+ 内存缓存 + 兜底字母贴片。"""
from __future__ import annotations

import ctypes
import os
import uuid
from ctypes import wintypes

from PIL import Image, ImageDraw, ImageFont

from . import theme
from . import winapi as W

SHGFI_ICON = 0x100
SHGFI_LARGEICON = 0x000
SHGFI_SMALLICON = 0x001
SHGFI_USEFILEATTRIBUTES = 0x010
SHGFI_SYSICONINDEX = 0x4000
SHGFI_TYPENAME = 0x400
SHGFI_DISPLAYNAME = 0x200

SHIL_LARGE = 0
SHIL_SMALL = 1
SHIL_EXTRALARGE = 2
SHIL_JUMBO = 4
ILD_TRANSPARENT = 1

BI_RGB = 0

shell32 = W.shell32
user32 = W.user32
gdi32 = W.gdi32

_IID_IImageList = uuid.UUID("{46EB5926-582E-4017-9FDF-E8998DAA0950}")


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_uuid(cls, u: uuid.UUID) -> "GUID":
        b = u.bytes_le
        g = cls()
        g.Data1 = int.from_bytes(b[0:4], "little")
        g.Data2 = int.from_bytes(b[4:6], "little")
        g.Data3 = int.from_bytes(b[6:8], "little")
        for i in range(8):
            g.Data4[i] = b[8 + i]
        return g


class SHFILEINFOW(ctypes.Structure):
    _fields_ = [
        ("hIcon", wintypes.HICON),
        ("iIcon", ctypes.c_int),
        ("dwAttributes", wintypes.DWORD),
        ("szDisplayName", wintypes.WCHAR * 260),
        ("szTypeName", wintypes.WCHAR * 80),
    ]


shell32.SHGetFileInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p,
                                   wintypes.UINT, wintypes.UINT]
shell32.SHGetFileInfoW.restype = ctypes.c_void_p
shell32.SHGetImageList.argtypes = [ctypes.c_int, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
shell32.SHGetImageList.restype = ctypes.c_long

_com_cache: dict[int, ctypes.c_void_p] = {}
_cache: dict[tuple, Image.Image] = {}


def _com(ptr: int, index: int, restype, *argtypes):
    """取 COM 接口 vtable 第 index 个方法。"""
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))
    addr = vtbl[0][index]
    proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return proto(addr)


def _image_list(shil: int):
    if shil in _com_cache:
        return _com_cache[shil]
    iid = GUID.from_uuid(_IID_IImageList)
    out = ctypes.c_void_p()
    hr = shell32.SHGetImageList(shil, ctypes.byref(iid), ctypes.byref(out))
    if hr != 0 or not out:
        return None
    _com_cache[shil] = out
    return out


def _hicon_to_image(hicon: int, size: int) -> Image.Image | None:
    if not hicon:
        return None
    screen = user32.GetDC(None)
    try:
        memdc = gdi32.CreateCompatibleDC(screen)
        bmi = W.BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(W.BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = size
        bmi.bmiHeader.biHeight = -size
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bits = ctypes.c_void_p()
        hbmp = gdi32.CreateDIBSection(screen, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        old = gdi32.SelectObject(memdc, hbmp)
        ctypes.memset(bits, 0, size * size * 4)
        user32.DrawIconEx.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.HICON,
                                      ctypes.c_int, ctypes.c_int, wintypes.UINT,
                                      wintypes.HBRUSH, wintypes.UINT]
        user32.DrawIconEx(memdc, 0, 0, hicon, size, size, 0, None, 3)  # DI_NORMAL
        buf = ctypes.string_at(bits, size * size * 4)
        img = Image.frombuffer("RGBA", (size, size), buf, "raw", "BGRA", 0, 1).copy()
        gdi32.SelectObject(memdc, old)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(memdc)
        return img
    finally:
        user32.ReleaseDC(None, screen)


def _sys_index(path: str) -> tuple[int, str]:
    flags = SHGFI_SYSICONINDEX | SHGFI_TYPENAME
    if not os.path.exists(path):
        flags |= SHGFI_USEFILEATTRIBUTES
    info = SHFILEINFOW()
    if not shell32.SHGetFileInfoW(path, 0, ctypes.byref(info), ctypes.sizeof(info), flags):
        return -1, ""
    return info.iIcon, info.szTypeName


def _icon_from_layer(index: int, shil: int, native: int, size: int) -> Image.Image | None:
    """从指定尺寸的系统图标层取图标，再缩到目标尺寸。"""
    iml = _image_list(shil)
    if not iml or index < 0:
        return None
    hicon = ctypes.c_void_p()
    try:
        fn = _com(iml, 10, ctypes.c_long, ctypes.c_int, wintypes.DWORD,
                  ctypes.POINTER(ctypes.c_void_p))
        hr = fn(iml, ctypes.c_int(index), ILD_TRANSPARENT, ctypes.byref(hicon))
    except Exception:
        return None
    if hr != 0 or not hicon:
        return None
    img = _hicon_to_image(hicon.value, native)
    user32.DestroyIcon(hicon)
    if img is None or img.getchannel("A").getextrema()[1] == 0:
        return None
    if img.size != (size, size):
        img = img.resize((size, size), Image.LANCZOS)
    return img


def _detail_score(img: Image.Image) -> float:
    """粗略衡量图像的高频细节（越大越锐利）。"""
    g = img.convert("L").resize((32, 32), Image.LANCZOS)
    px = list(g.getdata())
    total = 0
    for y in range(31):
        for x in range(31):
            i = y * 32 + x
            total += abs(px[i] - px[i + 1]) + abs(px[i] - px[i + 32])
    return total / (31 * 31 * 2)


def _best_icon(index: int, size: int) -> Image.Image | None:
    """优先用原生尺寸最贴近目标的那一层。

    很多文件类型只有 48px 原图，系统会把它拉伸后放进 256px 的 JUMBO 层；
    取 JUMBO 再缩回来就成了糊的图标（还会带重采样振铃）。
    所以 ≤48px 时优先用 EXTRALARGE 原生 48px，完全不做缩放，和资源管理器一致。
    """
    order = ((SHIL_EXTRALARGE, 48), (SHIL_JUMBO, 256)) if size <= 48 else \
            ((SHIL_JUMBO, 256), (SHIL_EXTRALARGE, 48))
    for shil, native in order:
        img = _icon_from_layer(index, shil, native, size)
        if img is not None:
            return img
    return None


def _from_shell_hicon(path: str, size: int) -> Image.Image | None:
    flags = SHGFI_ICON | SHGFI_LARGEICON
    if not os.path.exists(path):
        flags |= SHGFI_USEFILEATTRIBUTES
    info = SHFILEINFOW()
    if not shell32.SHGetFileInfoW(path, 0, ctypes.byref(info), ctypes.sizeof(info), flags):
        return None
    if not info.hIcon:
        return None
    img = _hicon_to_image(info.hIcon, 48)
    user32.DestroyIcon(info.hIcon)
    if img is None:
        return None
    if img.size != (size, size):
        img = img.resize((size, size), Image.LANCZOS)
    return img


_TILE_COLORS = {
    "doc": ((232, 238, 248), (58, 92, 160)),
    "pdf": ((248, 232, 232), (176, 58, 58)),
    "img": ((232, 246, 236), (46, 138, 86)),
    "zip": ((250, 242, 228), (166, 116, 40)),
    "media": ((236, 236, 250), (98, 78, 176)),
    "exe": ((236, 238, 244), (92, 100, 120)),
    "folder": ((250, 236, 206), (196, 152, 52)),
}


def _fallback_tile(path: str, size: int) -> Image.Image:
    ext = ""
    if os.path.isdir(path):
        kind = "folder"
    else:
        ext = os.path.splitext(path)[1].lower().lstrip(".")
        if ext in {"pdf"}:
            kind = "pdf"
        elif ext in {"doc", "docx", "txt", "md", "rtf", "wps"}:
            kind = "doc"
        elif ext in {"png", "jpg", "jpeg", "gif", "bmp", "webp", "psd", "svg"}:
            kind = "img"
        elif ext in {"zip", "rar", "7z", "tar", "gz", "iso"}:
            kind = "zip"
        elif ext in {"mp4", "mkv", "avi", "mp3", "wav", "flac", "mov"}:
            kind = "media"
        else:
            kind = "exe"
    bg, fg = _TILE_COLORS[kind]
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = max(1, size // 16)
    r = max(3, size // 6)
    d.rounded_rectangle([pad, pad, size - pad - 1, size - pad - 1], radius=r, fill=bg + (255,))
    label = (ext[:3] or "?") if kind != "folder" else "夹"
    fs = max(9, int(size * 0.34))
    try:
        font = ImageFont.truetype(theme.FONT_BOLD, fs)
    except Exception:
        font = ImageFont.load_default()
    d.text((size / 2, size / 2 + 1), label.upper(), font=font, fill=fg + (255,), anchor="mm")
    return img


def get_icon(path: str, size: int = 44) -> Image.Image:
    """拿某个路径的图标（带缓存）。失败时返回字母贴片。"""
    try:
        st = os.stat(path)
        key = (path, size, int(st.st_mtime), st.st_size)
    except OSError:
        key = (path, size, 0, 0)
    hit = _cache.get(key)
    if hit is not None:
        return hit
    img = None
    try:
        idx, _ = _sys_index(path)
        if idx >= 0:
            img = _best_icon(idx, size)
    except Exception:
        img = None
    if img is None:
        try:
            img = _from_shell_hicon(path, size)
        except Exception:
            img = None
    if img is None:
        img = _fallback_tile(path, size)
    if len(_cache) > 1200:
        _cache.clear()
    _cache[key] = img
    return img


def type_name(path: str) -> str:
    try:
        flags = SHGFI_TYPENAME
        if not os.path.exists(path):
            flags |= SHGFI_USEFILEATTRIBUTES
        info = SHFILEINFOW()
        shell32.SHGetFileInfoW(path, 0, ctypes.byref(info), ctypes.sizeof(info), flags)
        return info.szTypeName or ""
    except Exception:
        return ""


def clear() -> None:
    _cache.clear()
