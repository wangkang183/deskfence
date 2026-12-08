"""深挖 DeskGo 的全屏渲染窗口：区域/分层/点击穿透/z 序/内容。"""
import ctypes
import os
import sys
from ctypes import wintypes

from PIL import Image

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindow.restype = wintypes.HWND
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.GetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN]
user32.GetLayeredWindowAttributes.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.COLORREF),
                                              ctypes.POINTER(ctypes.c_ubyte), ctypes.POINTER(wintypes.DWORD)]
gdi32.GetRgnBox.argtypes = [wintypes.HRGN, ctypes.POINTER(wintypes.RECT)]
gdi32.CreateRectRgn.restype = wintypes.HRGN
gdi32.CreateRectRgn.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]

ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumChildWindows.argtypes = [wintypes.HWND, ENUMPROC, wintypes.LPARAM]

pid_target = int(sys.argv[1]) if len(sys.argv) > 1 else 3908

# 找所有 TXMiniSkin（顶层 + 各顶层窗口的子窗口）
found = []


def visit(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value != pid_target:
        return
    cls = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, cls, 128)
    rc = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rc))
    found.append((hwnd, cls.value, (rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top)))
    user32.EnumChildWindows(hwnd, ENUMPROC(lambda h, l: (visit(h), True)[1]), 0)


def cb(hwnd, lparam):
    visit(hwnd)
    return True


user32.EnumWindows(ENUMPROC(cb), 0)

print(f"pid {pid_target} 的窗口: {len(found)}")
for hwnd, cls, rect in found:
    print(f"   {hwnd:#010x} [{cls}] {rect}")
for hwnd, cls, rect in found:
    if rect[2] < 50 or rect[3] < 50:
        continue
    st = user32.GetWindowLongW(hwnd, -16) & 0xFFFFFFFF
    ex = user32.GetWindowLongW(hwnd, -20) & 0xFFFFFFFF
    print(f"\nhwnd={hwnd:#x} class={cls} rect={rect}")
    print(f"  style={st:#010x} exstyle={ex:#010x} "
          f"(LAYERED={bool(ex & 0x80000)} TRANSPARENT={bool(ex & 0x20)} "
          f"ACCEPTFILES={bool(ex & 0x10)} NOACTIVATE={bool(ex & 0x8000000)})")
    # 区域
    h = gdi32.CreateRectRgn(0, 0, 0, 0)
    t = user32.GetWindowRgn(hwnd, h)
    box = wintypes.RECT()
    gdi32.GetRgnBox(h, ctypes.byref(box))
    print(f"  window rgn type={t} (0=NULL,1=SIMPLE,2=COMPLEX,3=ERROR) box=({box.left},{box.top},"
          f"{box.right - box.left},{box.bottom - box.top})")
    gdi32.DeleteObject(h)
    # 分层属性
    if ex & 0x80000:
        col = wintypes.COLORREF()
        alpha = ctypes.c_ubyte()
        flags = wintypes.DWORD()
        ok = user32.GetLayeredWindowAttributes(hwnd, ctypes.byref(col), ctypes.byref(alpha),
                                               ctypes.byref(flags))
        print(f"  layered attrs ok={ok} colorkey={col.value:#x} alpha={alpha.value} flags={flags.value:#x}")
    # z 序邻居
    prev = user32.GetWindow(hwnd, 3)  # GW_HWNDPREV
    nxt = user32.GetWindow(hwnd, 2)   # GW_HWNDNEXT
    for label, w2 in (("prev(上面)", prev), ("next(下面)", nxt)):
        if w2:
            c = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(w2, c, 128)
            p2 = wintypes.DWORD()
            user32.GetWindowThreadProcessId(w2, ctypes.byref(p2))
            print(f"  {label}: [{c.value}] pid={p2.value} hwnd={w2:#x}")
        else:
            print(f"  {label}: (无)")
    # 内容
    W_, H_ = rect[2], rect[3]
    screen = user32.GetDC(None)
    memdc = gdi32.CreateCompatibleDC(screen)
    gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    hbmp = gdi32.CreateCompatibleBitmap(screen, W_, H_)
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    old = gdi32.SelectObject(memdc, hbmp)
    user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
    ok = user32.PrintWindow(hwnd, memdc, 2)
    gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    buf = ctypes.create_string_buffer(W_ * H_ * 4)
    bmi = ctypes.create_string_buffer(40)
    ctypes.memset(bmi, 0, 40)
    ctypes.cast(bmi, ctypes.POINTER(wintypes.DWORD))[0] = 40
    ctypes.cast(ctypes.byref(bmi, 4), ctypes.POINTER(wintypes.LONG))[0] = W_
    ctypes.cast(ctypes.byref(bmi, 8), ctypes.POINTER(wintypes.LONG))[0] = -H_
    ctypes.cast(ctypes.byref(bmi, 12), ctypes.POINTER(wintypes.WORD))[0] = 1
    ctypes.cast(ctypes.byref(bmi, 14), ctypes.POINTER(wintypes.WORD))[0] = 32
    gdi32.GetDIBits(memdc, hbmp, 0, H_, buf, bmi, 0)
    img = Image.frombuffer("RGBA", (W_, H_), buf.raw, "raw", "BGRA", 0, 1).copy()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"spy_{hwnd & 0xffff:x}.png")
    img.convert("RGB").resize((W_ // 2, H_ // 2)).save(out)
    print(f"  PrintWindow={ok} → {out}")
    gdi32.SelectObject(memdc, old)
    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(memdc)
    user32.ReleaseDC(None, screen)

# 空桌面点命中谁（判断是否点击穿透）
for pt in ((1500, 700), (800, 1200), (2000, 300)):
    hwnd = user32.WindowFromPoint(wintypes.POINT(*pt))
    c = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, c, 128)
    p2 = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p2))
    print(f"WindowFromPoint{pt} -> [{c.value}] pid={p2.value} hwnd={hwnd:#x}")
