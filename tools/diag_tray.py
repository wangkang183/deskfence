"""诊断：NOTIFYICONDATAW 的 cbSize 到底该给多少，Shell_NotifyIconW 才接受。"""
import ctypes
import os
import sys
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import tray, winapi as W
from app.tray import NOTIFYICONDATAW, NIF_MESSAGE, NIF_ICON, NIF_TIP, NIM_ADD, NIM_DELETE

shell32 = tray.shell32
print("sizeof(NOTIFYICONDATAW) =", ctypes.sizeof(NOTIFYICONDATAW))
for f in NOTIFYICONDATAW._fields_:
    print(f"  {f[0]:<20} offset={getattr(NOTIFYICONDATAW, f[0]).offset:<5} size={getattr(NOTIFYICONDATAW, f[0]).size}")

W.co_init()
W._register_class("TrayProbe")
hwnd = W.user32.CreateWindowExW(0, "TrayProbe", "probe", 0, 0, 0, 0, 0, None, None,
                                W.kernel32.GetModuleHandleW(None), None)
print("hwnd", hex(hwnd))

hicon = W.image_to_hicon(tray.tray_image(32))
print("hicon", hex(hicon) if hicon else None)

WM_TRAY = 0x8000 + 1
for size in (ctypes.sizeof(NOTIFYICONDATAW), 976, 968, 952, 936, 928, 504, 168, 88):
    nid = NOTIFYICONDATAW()
    nid.cbSize = size
    nid.hWnd = hwnd
    nid.uID = 1
    nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
    nid.uCallbackMessage = WM_TRAY
    nid.hIcon = hicon
    nid.szTip = "probe"
    ok = bool(shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)))
    print(f"  cbSize={size:<5} NIM_ADD -> {ok}")
    if ok:
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
        break
