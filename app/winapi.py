"""Win32 底层封装：分层窗口（逐像素透明）、Shell 操作、桌面图标开关、开机自启。

只依赖 ctypes，不依赖 pywin32/pywinui（这台机器上它们不可用）。
"""
from __future__ import annotations

import ctypes
import os
import sys
import traceback
import uuid
from ctypes import wintypes

import numpy as np
from PIL import Image

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
ole32 = ctypes.WinDLL("ole32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# ------------------------------------------------------------------ 常量
WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOPMOST = 0x00000008
WS_EX_ACCEPTFILES = 0x00000010
WS_EX_APPWINDOW = 0x00040000

ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
GA_ROOT = 2
MA_NOACTIVATE = 3
HWND_BOTTOM = 1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_NOZORDER = 0x0004
SWP_SHOWWINDOW = 0x0040
SWP_NOREDRAW = 0x0008

WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_PAINT = 0x000F
WM_ERASEBKGND = 0x0014
WM_MOUSEACTIVATE = 0x0021
WM_SETCURSOR = 0x0020
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MOUSEWHEEL = 0x020A
WM_CONTEXTMENU = 0x007B
WM_CAPTURECHANGED = 0x0215
WM_DPICHANGED = 0x02E0
WM_APP_ACTIVATE = 0x8000 + 100   # 第二个实例被启动时，通知已有实例"我在这里"
WM_QUERYENDSESSION = 0x0011
WM_ENDSESSION = 0x0016
WM_MOUSELEAVE = 0x02A3
WM_DROPFILES = 0x0233
TME_LEAVE = 0x00000002


class TRACKMOUSEEVENT(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("hwndTrack", wintypes.HWND), ("dwHoverTime", wintypes.DWORD)]


def track_leave(hwnd) -> None:
    tme = TRACKMOUSEEVENT()
    tme.cbSize = ctypes.sizeof(TRACKMOUSEEVENT)
    tme.dwFlags = TME_LEAVE
    tme.hwndTrack = hwnd
    tme.dwHoverTime = 0
    user32.TrackMouseEvent(ctypes.byref(tme))

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
GET_KEYSTATE_WPARAM = lambda wp: (int(wp) >> 16) & 0xFFFF
GET_WHEEL_DELTA = lambda wp: ((int(wp) >> 16) & 0xFFFF) - (65536 if ((int(wp) >> 16) & 0x8000) else 0)

IDC_ARROW = 32512
IDC_HAND = 32649
IDC_SIZEWE = 32644
IDC_SIZENS = 32645
IDC_SIZENWSE = 32642
IDC_SIZENESW = 32643
IDC_SIZEALL = 32646

SM_CXSCREEN = 0
SM_CYSCREEN = 1
SPI_GETWORKAREA = 48

FO_DELETE = 3
FOF_ALLOWUNDO = 0x0040
FOF_NOCONFIRMATION = 0x0010
FOF_NOERRORUI = 0x0400
FOF_SILENT = 0x0004
SEE_MASK_INVOKEIDLIST = 0x0000000C
SEE_MASK_NOCLOSEPROCESS = 0x00000040

# ------------------------------------------------------------------ 结构体
LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", ctypes.c_void_p),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class SHELLEXECUTEINFOW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("fMask", ctypes.c_ulong),
        ("hwnd", wintypes.HWND),
        ("lpVerb", wintypes.LPCWSTR),
        ("lpFile", wintypes.LPCWSTR),
        ("lpParameters", wintypes.LPCWSTR),
        ("lpDirectory", wintypes.LPCWSTR),
        ("nShow", ctypes.c_int),
        ("hInstApp", wintypes.HINSTANCE),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", wintypes.LPCWSTR),
        ("hkeyClass", wintypes.HKEY),
        ("dwHotKey", wintypes.DWORD),
        ("hIcon", wintypes.HANDLE),
        ("hProcess", wintypes.HANDLE),
    ]


class SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", wintypes.WORD),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


class ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", wintypes.HBITMAP),
        ("hbmColor", wintypes.HBITMAP),
    ]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [
        ("hdc", wintypes.HDC),
        ("fErase", wintypes.BOOL),
        ("rcPaint", wintypes.RECT),
        ("fRestore", wintypes.BOOL),
        ("fIncUpdate", wintypes.BOOL),
        ("rgbReserved", ctypes.c_byte * 32),
    ]


# ------------------------------------------------------------------ 原型声明
user32.DefWindowProcW.restype = LRESULT
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]

WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM)

user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.RegisterClassW.restype = wintypes.ATOM
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.GetDC.restype = wintypes.HDC
user32.GetDC.argtypes = [wintypes.HWND]
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.LoadCursorW.restype = wintypes.HANDLE
user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
user32.SetCursor.argtypes = [wintypes.HANDLE]
user32.SetCapture.restype = wintypes.HWND
user32.SetCapture.argtypes = [wintypes.HWND]
user32.ReleaseCapture.argtypes = []
user32.GetCapture.restype = wintypes.HWND
user32.MessageBeep.argtypes = [wintypes.UINT]
user32.UpdateLayeredWindow.argtypes = [
    wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT), ctypes.POINTER(wintypes.SIZE),
    wintypes.HDC, ctypes.POINTER(wintypes.POINT), wintypes.COLORREF,
    ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD,
]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.SendMessageW.restype = LRESULT
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
user32.SetWindowLongPtrW.restype = ctypes.c_void_p
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
user32.GetWindowLongPtrW.restype = ctypes.c_void_p
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.LoadImageW.restype = wintypes.HANDLE
user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                              ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.CreateIconIndirect.argtypes = [ctypes.POINTER(ICONINFO)]
user32.CreateIconIndirect.restype = wintypes.HICON
user32.DestroyIcon.argtypes = [wintypes.HICON]
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = ctypes.c_int
user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                wintypes.UINT, wintypes.UINT, wintypes.UINT]
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = LRESULT
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.BeginPaint.restype = wintypes.HDC
user32.BeginPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.EndPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.ValidateRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.TrackMouseEvent.argtypes = [ctypes.POINTER(TRACKMOUSEEVENT)]

# 剪贴板（在格子里"复制/粘贴文件"用）
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.CloseClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.restype = wintypes.BOOL
user32.GetClipboardData.restype = wintypes.HANDLE
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
user32.RegisterClipboardFormatW.restype = wintypes.UINT
user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]

# 进程/窗口枚举（"已经在跑就切前台"用）
_WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.GetForegroundWindow.restype = wintypes.HWND
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.AttachThreadInput.restype = wintypes.BOOL
user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.BringWindowToTop.restype = wintypes.BOOL
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
kernel32.Process32FirstW.restype = wintypes.BOOL
kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
kernel32.Process32NextW.restype = wintypes.BOOL
kernel32.GetCurrentThreadId.restype = wintypes.DWORD


def _enum_proc(fn):
    return _WNDENUMPROC(fn)
shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
shell32.DragQueryFileW.restype = wintypes.UINT
shell32.DragFinish.argtypes = [ctypes.c_void_p]

gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.POINTER(BITMAPINFO), wintypes.UINT,
                                   ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.CreateBitmap.restype = wintypes.HBITMAP
gdi32.CreateBitmap.argtypes = [ctypes.c_int, ctypes.c_int, wintypes.UINT, wintypes.UINT, ctypes.c_void_p]

shell32.ShellExecuteW.restype = wintypes.HINSTANCE
shell32.ShellExecuteW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                  wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_int]
shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
shell32.SHFileOperationW.argtypes = [ctypes.POINTER(SHFILEOPSTRUCTW)]
shell32.SHFileOperationW.restype = ctypes.c_int

ole32.CoInitializeEx.restype = ctypes.c_long
ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
ole32.RegisterDragDrop.argtypes = [wintypes.HWND, ctypes.c_void_p]
ole32.RegisterDragDrop.restype = ctypes.c_long
ole32.RevokeDragDrop.argtypes = [wintypes.HWND]
ole32.RevokeDragDrop.restype = ctypes.c_long
ole32.ReleaseStgMedium.argtypes = [ctypes.c_void_p]
ole32.OleFlushClipboard.argtypes = []

kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]

# ------------------------------------------------------------------ 工具
def loword(lp: int) -> int:
    v = int(lp) & 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def hiword(lp: int) -> int:
    v = (int(lp) >> 16) & 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def get_cursor_pos() -> tuple[int, int]:
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def screen_size() -> tuple[int, int]:
    return user32.GetSystemMetrics(SM_CXSCREEN), user32.GetSystemMetrics(SM_CYSCREEN)


def work_area() -> tuple[int, int, int, int]:
    rc = wintypes.RECT()
    if not user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rc), 0):
        return 0, 0, *screen_size()
    return rc.left, rc.top, rc.right, rc.bottom


def dpi_scale() -> float:
    try:
        fn = user32.GetDpiForSystem
        fn.restype = ctypes.c_uint
        return max(1.0, fn() / 96.0)
    except Exception:
        return 1.0


def integrity_level() -> str:
    """当前进程令牌完整性级别（Low/Medium/High）。托盘这类跨进程 Shell 调用受它限制。"""
    try:
        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        advapi32.OpenProcessToken.restype = ctypes.c_int
        advapi32.OpenProcessToken.argtypes = [ctypes.c_void_p, ctypes.c_ulong,
                                              ctypes.POINTER(ctypes.c_void_p)]
        token = ctypes.c_void_p()
        if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), 0x0008,
                                         ctypes.byref(token)):
            return "?"
        try:
            size = ctypes.c_ulong(0)
            advapi32.GetTokenInformation(token, 25, None, 0, ctypes.byref(size))
            buf = ctypes.create_string_buffer(size.value)
            if not advapi32.GetTokenInformation(token, 25, buf, size.value, ctypes.byref(size)):
                return "?"
            sid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]
            count = ctypes.cast(sid + 1, ctypes.POINTER(ctypes.c_ubyte))[0]
            sub = ctypes.cast(sid + 8, ctypes.POINTER(ctypes.c_ulong))[count - 1]
            return {0x1000: "Low", 0x2000: "Medium", 0x3000: "High",
                    0x4000: "System"}.get(sub, hex(sub))
        finally:
            kernel32.CloseHandle(token)
    except Exception:
        return "?"


def co_init() -> bool:
    """拖放需要的是 OleInitialize（不是 CoInitializeEx），否则 RegisterDragDrop 会失败。"""
    try:
        ole32.OleInitialize.restype = ctypes.c_long
        ole32.OleInitialize.argtypes = [ctypes.c_void_p]
        hr = ole32.OleInitialize(None)
        if hr in (0, 1):  # S_OK / S_FALSE
            return True
    except Exception:
        pass
    hr = ole32.CoInitializeEx(None, 2)  # STA
    return hr in (0, 1)


# ------------------------------------------------------------------ Shell
def shell_open(path: str) -> bool:
    try:
        r = shell32.ShellExecuteW(None, "open", path, None, None, 1)
        return int(r) > 32
    except Exception:
        return False


def shell_select(path: str) -> bool:
    try:
        r = shell32.ShellExecuteW(None, "open", "explorer.exe", f'/select,"{path}"', None, 1)
        return int(r) > 32
    except Exception:
        return False


def shell_properties(path: str) -> None:
    sei = SHELLEXECUTEINFOW()
    sei.cbSize = ctypes.sizeof(SHELLEXECUTEINFOW)
    sei.fMask = SEE_MASK_INVOKEIDLIST
    sei.lpVerb = "properties"
    sei.lpFile = path
    sei.nShow = 1
    shell32.ShellExecuteExW(ctypes.byref(sei))


# ------------------------------------------------------------------ 快捷方式 / 进程
class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]


CLSID_SHELLLINK = "{00021401-0000-0000-C000-000000000046}"
IID_ISHELLLINKW = "{000214F9-0000-0000-C000-000000000046}"
IID_IPERSISTFILE = "{0000010b-0000-0000-C000-000000000046}"

ole32.CLSIDFromString.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(_GUID)]
ole32.CLSIDFromString.restype = ctypes.c_long
ole32.CoCreateInstance.argtypes = [ctypes.POINTER(_GUID), ctypes.c_void_p, wintypes.DWORD,
                                   ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)]
ole32.CoCreateInstance.restype = ctypes.c_long


def _guid(text: str) -> _GUID:
    g = _GUID()
    ole32.CLSIDFromString(text, ctypes.byref(g))
    return g


def _vt(ptr, index: int, restype, *argtypes):
    """取 COM 接口第 index 个方法（第 0/1/2 是 IUnknown）。"""
    table = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(table[index])


def resolve_shortcut(path: str) -> str:
    """.lnk → 它的目标路径；解析不出来返回空串。"""
    link = ctypes.c_void_p()
    try:
        clsid, iid = _guid(CLSID_SHELLLINK), _guid(IID_ISHELLLINKW)
        if ole32.CoCreateInstance(ctypes.byref(clsid), None, 1, ctypes.byref(iid),
                                  ctypes.byref(link)) != 0 or not link:
            return ""
        pf = ctypes.c_void_p()
        iid_pf = _guid(IID_IPERSISTFILE)
        qi = _vt(link, 0, ctypes.c_long, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))
        if qi(link, ctypes.byref(iid_pf), ctypes.byref(pf)) != 0 or not pf:
            return ""
        try:
            load = _vt(pf, 5, ctypes.c_long, wintypes.LPCWSTR, wintypes.DWORD)
            if load(pf, path, 0) != 0:
                return ""
            buf = ctypes.create_unicode_buffer(1024)
            getpath = _vt(link, 3, ctypes.c_long, wintypes.LPWSTR, ctypes.c_int,
                          ctypes.c_void_p, wintypes.DWORD)
            if getpath(link, buf, 1024, None, 0) != 0:
                return ""
            return buf.value
        finally:
            _vt(pf, 2, ctypes.c_ulong)(pf)
    except Exception:
        return ""
    finally:
        if link:
            try:
                _vt(link, 2, ctypes.c_ulong)(link)
            except Exception:
                pass


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]


def processes_of(image: str) -> set[int]:
    """按 exe 文件名（如 熊猫上网.exe）列出正在运行的进程 id。"""
    out: set[int] = set()
    snap = kernel32.CreateToolhelp32Snapshot(2, 0)      # TH32CS_SNAPPROCESS
    if not snap or int(snap) == -1:
        return out
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        want = image.casefold()
        while ok:
            if entry.szExeFile.casefold() == want:
                out.add(int(entry.th32ProcessID))
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return out


def windows_of(pids: set[int]) -> list[int]:
    """这些进程的可见顶层窗口（最小化的也算，会被 activate_window 还原）。"""
    found: list[tuple[int, int]] = []

    def cb(hwnd, _lp):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd):
            rc = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rc))
            area = abs(rc.right - rc.left) * abs(rc.bottom - rc.top)
            if user32.IsIconic(hwnd):
                area = 1          # 最小化的窗口 rect 在屏幕外，别被面积过滤掉
            if area > 0:
                found.append((area, int(hwnd)))
        return True

    user32.EnumWindows(_enum_proc(cb), 0)
    return [h for _, h in sorted(found, reverse=True)]


def window_class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, buf, 128)
    return buf.value


def activate_window(hwnd: int) -> bool:
    """把窗口还原并切到前台（绕过前台锁）。"""
    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)      # SW_RESTORE
        if user32.SetForegroundWindow(hwnd):
            return True
        fg = user32.GetForegroundWindow()
        tid_fg = user32.GetWindowThreadProcessId(fg, None)
        tid_me = kernel32.GetCurrentThreadId()
        user32.AttachThreadInput(tid_fg, tid_me, True)
        user32.BringWindowToTop(hwnd)
        ok = bool(user32.SetForegroundWindow(hwnd))
        user32.AttachThreadInput(tid_fg, tid_me, False)
        return ok
    except Exception:
        return False


def recycle(paths: list[str]) -> None:
    if not paths:
        return
    buf = "\0".join(paths) + "\0\0"
    op = SHFILEOPSTRUCTW()
    op.hwnd = None
    op.wFunc = FO_DELETE
    op.pFrom = buf
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_NOERRORUI | FOF_SILENT
    shell32.SHFileOperationW(ctypes.byref(op))


# ------------------------------------------------------------------ 桌面图标
def _desktop_defview():
    progman = user32.FindWindowW("Progman", None)
    if progman:
        dv = user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
        if dv:
            return dv
    # 壁纸通过 WorkerW 承载时，DefView 会挂在某个 WorkerW 下
    worker = None
    while True:
        worker = user32.FindWindowExW(None, worker, "WorkerW", None)
        if not worker:
            break
        dv = user32.FindWindowExW(worker, None, "SHELLDLL_DefView", None)
        if dv:
            return dv
    return None


def ensure_defview_visible() -> bool:
    """保证桌面图标层是"活着"的（右键菜单、拖放都靠它），图标本身另用 HideIcons 控制。"""
    dv = _desktop_defview()
    if not dv:
        return False
    if not user32.IsWindowVisible(dv):
        user32.ShowWindow(dv, 5)   # SW_SHOW
    return True


def show_desktop_context_menu(sx: int, sy: int) -> bool:
    """把右键转交给桌面，弹出系统自带的桌面菜单（新建/刷新/显示设置…）。"""
    dv = _desktop_defview()
    if not dv:
        return False
    lp = (sy & 0xFFFF) << 16 | (sx & 0xFFFF)
    user32.PostMessageW(dv, 0x007B, 0, lp)   # WM_CONTEXTMENU
    return True


def desktop_icons_visible() -> bool:
    """桌面图标当前是否可见（读 HideIcons，而不是看 DefView 的可见性）。

    注意：不能用隐藏 SHELLDLL_DefView 的方式来隐藏图标——桌面右键菜单就是
    DefView 提供的，整个藏起来会让"桌格之外"的右键全部失效。
    """
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced")
        try:
            val, _ = winreg.QueryValueEx(key, "HideIcons")
        except FileNotFoundError:
            val = 0
        finally:
            winreg.CloseKey(key)
        return not bool(val)
    except Exception:
        return True


def set_desktop_icons_visible(visible: bool) -> bool:
    """用 shell 自己的「显示桌面图标」命令切换（WM_COMMAND 0x7402）。

    这条命令会立即生效、同时写 HideIcons，而且 DefView 一直保持可见，
    所以桌面右键菜单、把文件拖到桌面这些行为都还在。
    """
    if desktop_icons_visible() == visible:
        return True
    dv = _desktop_defview()
    if not dv:
        return False
    user32.SendMessageW(dv, 0x0111, 0x7402, 0)
    return desktop_icons_visible() == visible


# ------------------------------------------------------------------ HICON
def image_to_hicon(img: Image.Image) -> int:
    """PIL 图像 → HICON（用于托盘图标）。"""
    img = img.convert("RGBA")
    w, h = img.size
    screen = user32.GetDC(None)
    try:
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bits = ctypes.c_void_p()
        hbm_color = gdi32.CreateDIBSection(screen, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        prem = np.asarray(img.convert("RGBa"))
        bgra = np.ascontiguousarray(prem[:, :, [2, 1, 0, 3]])
        ctypes.memmove(bits, bgra.ctypes.data, bgra.nbytes)
        hbm_mask = gdi32.CreateBitmap(w, h, 1, 1, None)
        info = ICONINFO()
        info.fIcon = True
        info.hbmMask = hbm_mask
        info.hbmColor = hbm_color
        hicon = user32.CreateIconIndirect(ctypes.byref(info))
        gdi32.DeleteObject(hbm_color)
        gdi32.DeleteObject(hbm_mask)
        return hicon
    finally:
        user32.ReleaseDC(None, screen)


# ------------------------------------------------------------------ 分层窗口
_instances: dict[int, "LayeredWindow"] = {}
_atoms: dict[str, int] = {}
_cursor_cache: dict[int, int] = {}
# 调试开关：还原「拖动闪动」的旧行为，用于 A/B 对照（正常启动不会设置）
_LEGACY_DRAG = os.environ.get("DESKFENCE_LEGACY_DRAG") == "1"


def drop_paths_from_hdrop(hdrop: int) -> list[str]:
    """WM_DROPFILES 的 wParam 就是 HDROP，直接问它要文件列表。"""
    out: list[str] = []
    try:
        count = shell32.DragQueryFileW(ctypes.c_void_p(hdrop), 0xFFFFFFFF, None, 0)
        for i in range(int(count)):
            buf = ctypes.create_unicode_buffer(1024)
            if shell32.DragQueryFileW(ctypes.c_void_p(hdrop), i, buf, 1024):
                out.append(buf.value)
    except Exception:
        pass
    return out


# ------------------------------------------------------------------ 文件剪贴板
CF_HDROP = 15
DROPEFFECT_COPY = 1
GMEM_MOVEABLE = 0x0002


class DROPFILES(ctypes.Structure):
    _fields_ = [("pFiles", wintypes.DWORD), ("pt", wintypes.POINT),
                ("fNC", wintypes.BOOL), ("fWide", wintypes.BOOL)]


def _make_hdrop(paths: list[str]) -> int | None:
    """把路径列表打包成 CF_HDROP 需要的全局内存块（调用方/系统负责释放）。"""
    payload = "".join(p + "\0" for p in paths) + "\0"
    data = payload.encode("utf-16-le")
    total = ctypes.sizeof(DROPFILES) + len(data)
    hglobal = kernel32.GlobalAlloc(GMEM_MOVEABLE, total)
    if not hglobal:
        return None
    ptr = kernel32.GlobalLock(hglobal)
    if not ptr:
        kernel32.GlobalFree(hglobal)
        return None
    try:
        head = DROPFILES()
        head.pFiles = ctypes.sizeof(DROPFILES)
        head.fWide = True
        ctypes.memmove(ptr, ctypes.byref(head), ctypes.sizeof(DROPFILES))
        ctypes.memmove(ptr + ctypes.sizeof(DROPFILES), data, len(data))
    finally:
        kernel32.GlobalUnlock(hglobal)
    return hglobal


def set_clipboard_files(paths: list[str]) -> bool:
    """把文件放进剪贴板（之后可以在资源管理器里 Ctrl+V 粘贴）。"""
    paths = [p for p in paths if os.path.exists(p)]
    if not paths:
        return False
    hglobal = _make_hdrop(paths)
    if not hglobal:
        return False
    if not user32.OpenClipboard(None):
        kernel32.GlobalFree(hglobal)
        return False
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_HDROP, hglobal):
            kernel32.GlobalFree(hglobal)
            return False
        # 交给系统了，不要再 free
        # 顺便把"首选拖放效果"标成复制，避免某些程序当成剪切
        fmt = user32.RegisterClipboardFormatW("Preferred DropEffect")
        if fmt:
            eff = kernel32.GlobalAlloc(GMEM_MOVEABLE, 4)
            if eff:
                p = kernel32.GlobalLock(eff)
                if p:
                    ctypes.memmove(p, ctypes.byref(wintypes.DWORD(DROPEFFECT_COPY)), 4)
                    kernel32.GlobalUnlock(eff)
                    if not user32.SetClipboardData(fmt, eff):
                        kernel32.GlobalFree(eff)
        return True
    finally:
        user32.CloseClipboard()


def clipboard_files() -> list[str]:
    """剪贴板里如果有文件（CF_HDROP），返回它们；否则空列表。"""
    if not user32.OpenClipboard(None):
        return []
    try:
        if not user32.IsClipboardFormatAvailable(CF_HDROP):
            return []
        handle = user32.GetClipboardData(CF_HDROP)
        if not handle:
            return []
        return drop_paths_from_hdrop(int(handle))
    except Exception:
        return []
    finally:
        user32.CloseClipboard()


def _wndproc(hwnd, msg, wparam, lparam):
    # 这几条在派发给具体实例之前统一处理，避免子类漏掉导致更新区不清、系统反复合成（拖窗闪动）
    if msg == WM_PAINT:
        if not _LEGACY_DRAG:
            ps = PAINTSTRUCT()
            user32.BeginPaint(hwnd, ctypes.byref(ps))
            user32.EndPaint(hwnd, ctypes.byref(ps))
        return 0
    if msg == WM_DROPFILES:
        inst = _instances.get(int(hwnd))
        paths = drop_paths_from_hdrop(int(wparam))
        try:
            shell32.DragFinish(ctypes.c_void_p(int(wparam)))
        except Exception:
            pass
        if inst is not None and paths:
            try:
                inst.on_drop_files(paths)
            except Exception:
                traceback.print_exc()
        return 0
    if msg == WM_APP_ACTIVATE:
        # 第二个实例被启动（用户又点了一次快捷方式）：把格子冒出来示意一下
        inst = _instances.get(int(hwnd))
        if inst is not None:
            try:
                inst.on_activate()
            except Exception:
                traceback.print_exc()
        return 0
    if msg == WM_QUERYENDSESSION:
        # 关机/注销：先把状态落盘，再放行系统
        inst = _instances.get(int(hwnd))
        if inst is not None:
            try:
                inst.on_session_end()
            except Exception:
                traceback.print_exc()
        return 1
    if msg == WM_ENDSESSION:
        inst = _instances.get(int(hwnd))
        if inst is not None:
            try:
                inst.on_session_end()
            except Exception:
                traceback.print_exc()
        return 0
    if msg == WM_ERASEBKGND:
        return 1
    if msg == WM_MOUSEACTIVATE:
        return MA_NOACTIVATE
    inst = _instances.get(int(hwnd))
    if inst is not None:
        try:
            res = inst.on_message(int(msg), wparam, lparam)
            if res is not None:
                return res
        except Exception:
            traceback.print_exc()
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


_wndproc_cb = WNDPROC(_wndproc)


def _register_class(name: str) -> int:
    if name in _atoms:
        return _atoms[name]
    wc = WNDCLASSW()
    wc.style = 0x0008  # CS_DBLCLKS：双击消息
    wc.lpfnWndProc = ctypes.cast(_wndproc_cb, ctypes.c_void_p)
    wc.hInstance = kernel32.GetModuleHandleW(None)
    wc.lpszClassName = name
    wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(IDC_ARROW))
    atom = user32.RegisterClassW(ctypes.byref(wc))
    if not atom:
        raise OSError(f"RegisterClassW failed: {ctypes.get_last_error()}")
    _atoms[name] = atom
    return atom


def set_cursor(kind: str) -> None:
    cid = {
        "arrow": IDC_ARROW,
        "hand": IDC_HAND,
        "sizewe": IDC_SIZEWE,
        "sizens": IDC_SIZENS,
        "sizenwse": IDC_SIZENWSE,
        "sizenesw": IDC_SIZENESW,
        "sizeall": IDC_SIZEALL,
    }.get(kind, IDC_ARROW)
    h = _cursor_cache.get(cid)
    if not h:
        h = user32.LoadCursorW(None, ctypes.c_void_p(cid))
        _cursor_cache[cid] = h
    user32.SetCursor(h)


class LayeredWindow:
    """一个 WS_EX_LAYERED 弹窗，内容由 PIL 渲染后整幅贴上去（逐像素 alpha）。"""

    CLASS_NAME = "DeskFenceLayer"

    def __init__(self, x: int, y: int, w: int, h: int, *, no_activate: bool = True,
                 topmost: bool = False, accept_files: bool = False):
        _register_class(self.CLASS_NAME)
        self.x, self.y, self.w, self.h = int(x), int(y), int(w), int(h)
        self._dib = None
        self._dib_size = (0, 0)
        ex = WS_EX_LAYERED | WS_EX_TOOLWINDOW
        if no_activate:
            ex |= WS_EX_NOACTIVATE
        if topmost:
            ex |= WS_EX_TOPMOST
        if accept_files:
            ex |= WS_EX_ACCEPTFILES
        self.hwnd = user32.CreateWindowExW(
            ex, self.CLASS_NAME, "", WS_POPUP, self.x, self.y, self.w, self.h,
            None, None, kernel32.GetModuleHandleW(None), None,
        )
        if not self.hwnd:
            raise OSError(f"CreateWindowExW failed: {ctypes.get_last_error()}")
        _instances[int(self.hwnd)] = self
        self.visible = False
        self.topmost = topmost
        self._capture = False
        if accept_files:
            shell32.DragAcceptFiles(self.hwnd, True)

    # -------- 生命周期
    def show(self) -> None:
        if not self.visible:
            user32.ShowWindow(self.hwnd, 4)  # SW_SHOWNOACTIVATE
            self.visible = True
            if self.topmost:
                self.raise_top()
            else:
                self.send_to_bottom()

    def hide(self) -> None:
        if self.visible:
            user32.ShowWindow(self.hwnd, 0)
            self.visible = False

    def destroy(self) -> None:
        _instances.pop(int(self.hwnd), None)
        self._free_dib()
        if self.hwnd:
            user32.DestroyWindow(self.hwnd)
            self.hwnd = None

    def send_to_bottom(self) -> None:
        user32.SetWindowPos(self.hwnd, HWND_BOTTOM, 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    def set_topmost(self, on: bool) -> None:
        """临时置顶（第二次点快捷方式时"冒出一下"用），不移动、不抢焦点。"""
        if on == self.topmost:
            return
        self.topmost = on
        user32.SetWindowPos(self.hwnd, -1 if on else HWND_BOTTOM, 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    def raise_top(self) -> None:
        user32.SetWindowPos(self.hwnd, -1, 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    def capture(self) -> None:
        user32.SetCapture(self.hwnd)
        self._capture = True

    def release_capture(self) -> None:
        if self._capture:
            user32.ReleaseCapture()
            self._capture = False

    def rect(self) -> tuple[int, int, int, int]:
        rc = wintypes.RECT()
        user32.GetWindowRect(self.hwnd, ctypes.byref(rc))
        return rc.left, rc.top, rc.right, rc.bottom

    # -------- 绘制
    def _free_dib(self) -> None:
        if self._dib:
            memdc, hbmp, old, bits = self._dib
            gdi32.SelectObject(memdc, old)
            gdi32.DeleteObject(hbmp)
            gdi32.DeleteDC(memdc)
            self._dib = None
            self._dib_size = (0, 0)

    def _ensure_dib(self, w: int, h: int):
        if self._dib and self._dib_size == (w, h):
            return self._dib
        self._free_dib()
        screen = user32.GetDC(None)
        try:
            memdc = gdi32.CreateCompatibleDC(screen)
            bmi = BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = w
            bmi.bmiHeader.biHeight = -h
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bits = ctypes.c_void_p()
            hbmp = gdi32.CreateDIBSection(screen, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
            old = gdi32.SelectObject(memdc, hbmp)
        finally:
            user32.ReleaseDC(None, screen)
        self._dib = (memdc, hbmp, old, bits)
        self._dib_size = (w, h)
        return self._dib

    def present(self, img: Image.Image | None = None) -> None:
        """把 RGBA 图像贴到窗口上（预乘 alpha），同时更新尺寸与位置。

        img=None 时只做「原子移动」：复用已有表面，一次 UpdateLayeredWindow 完成
        位置 + 合成，不产生 WM_PAINT，拖动时不会闪。
        """
        if not self.hwnd:
            return
        w, h = self.w, self.h
        if img is None:
            if self._dib is None or self._dib_size != (w, h):
                return
            memdc = self._dib[0]
        else:
            memdc, hbmp, old, bits = self._ensure_dib(w, h)
            if img.size != (w, h):
                img = img.resize((w, h), Image.LANCZOS)
            prem = np.asarray(img.convert("RGBa"))
            bgra = np.ascontiguousarray(prem[:, :, [2, 1, 0, 3]])
            ctypes.memmove(bits, bgra.ctypes.data, bgra.nbytes)
        dst = wintypes.POINT(self.x, self.y)
        size = wintypes.SIZE(w, h)
        src = wintypes.POINT(0, 0)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        user32.UpdateLayeredWindow(self.hwnd, None, ctypes.byref(dst), ctypes.byref(size),
                                   memdc, ctypes.byref(src), 0, ctypes.byref(blend), ULW_ALPHA)

    def move_to(self, x: int, y: int) -> None:
        x, y = int(x), int(y)
        if x == self.x and y == self.y:
            return
        self.x, self.y = x, y
        if _LEGACY_DRAG:
            user32.SetWindowPos(self.hwnd, None, x, y, 0, 0,
                                SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOZORDER)
        elif self._dib is not None and self._dib_size == (self.w, self.h):
            # 原子移动：不触发重绘，拖动跟手不闪
            self.present(None)
        else:
            user32.SetWindowPos(self.hwnd, None, x, y, 0, 0,
                                SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOZORDER | SWP_NOREDRAW)

    def resize_to(self, w: int, h: int) -> None:
        w, h = int(w), int(h)
        if (w, h) == (self.w, self.h):
            return
        self.w, self.h = w, h
        # 尺寸交给下一次 present() 原子生效；只有还没贴过图时才需要立刻改窗口大小
        if self._dib is None:
            user32.SetWindowPos(self.hwnd, None, 0, 0, w, h,
                                SWP_NOMOVE | SWP_NOACTIVATE | SWP_NOZORDER | SWP_NOREDRAW)

    # -------- 消息
    def on_drop_files(self, paths: list[str]) -> None:
        """WS_EX_ACCEPTFILES 收到文件拖放时的回调（子类覆盖）。"""
        return None

    def on_session_end(self) -> None:
        """关机/注销前被系统通知（子类覆盖，用来落盘状态）。"""
        return None

    def on_activate(self) -> None:
        """被"第二次启动"唤醒（子类覆盖）。"""
        return None

    def on_message(self, msg: int, wparam: int, lparam: int):
        if msg == WM_MOUSEACTIVATE:
            return MA_NOACTIVATE
        if msg == WM_PAINT or msg == WM_ERASEBKGND:
            return 0
        return None


# ------------------------------------------------------------------ 开机自启
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_APP_NAME = "DeskFence"


def _startup_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    entry = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.pyw")
    return f'"{pyw}" "{entry}"'


def autostart_enabled() -> bool:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
            val, _ = winreg.QueryValueEx(k, _APP_NAME)
            return bool(val)
    except OSError:
        return False


def set_autostart(enabled: bool) -> bool:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if enabled:
                winreg.SetValueEx(k, _APP_NAME, 0, winreg.REG_SZ, _startup_command())
            else:
                try:
                    winreg.DeleteValue(k, _APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


def autostart_command() -> str:
    """注册表里当前记的启动命令（没有则为空串）。"""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
            val, _ = winreg.QueryValueEx(k, _APP_NAME)
            return str(val or "")
    except OSError:
        return ""


def heal_autostart(frozen_only: bool = True) -> bool:
    """程序被挪过位置（重装/换目录）后，注册表里那条旧路径会失效——顺手修掉。

    `frozen_only=True` 时只在打包版里动手：开发时从源码跑 `main.pyw`，
    启动命令是 pythonw + 脚本路径，跟已安装版本的 exe 路径不同，
    这时候去"修正"反而会把用户的开机自启项改坏。

    返回 True 表示修过。
    """
    if frozen_only and not getattr(sys, "frozen", False):
        return False
    if not autostart_enabled():
        return False
    want = _startup_command()
    if autostart_command() == want:
        return False
    return set_autostart(True)
