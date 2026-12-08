"""最小托盘自检：建窗口 → 加托盘图标 → 打印结果。用于区分「代码问题」和「exe 被环境拦截」。"""
import ctypes
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import tray, winapi as W
from app.tray import NIM_ADD, NIM_DELETE, NIF_ICON, NIF_MESSAGE, NIF_TIP, NOTIFYICONDATAW


def integrity_level() -> str:
    """读取当前进程令牌的完整性级别（Low/Medium/High）。"""
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    kernel32.GetCurrentProcess.argtypes = []
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    advapi32.OpenProcessToken.restype = ctypes.c_int
    advapi32.OpenProcessToken.argtypes = [ctypes.c_void_p, ctypes.c_ulong,
                                          ctypes.POINTER(ctypes.c_void_p)]
    TOKEN_QUERY = 0x0008
    TokenIntegrityLevel = 25
    token = ctypes.c_void_p()
    if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), TOKEN_QUERY,
                                     ctypes.byref(token)):
        return f"OpenProcessToken失败 err={ctypes.get_last_error()}"
    try:
        size = ctypes.c_ulong(0)
        advapi32.GetTokenInformation(token, TokenIntegrityLevel, None, 0, ctypes.byref(size))
        buf = ctypes.create_string_buffer(size.value)
        if not advapi32.GetTokenInformation(token, TokenIntegrityLevel, buf, size.value,
                                            ctypes.byref(size)):
            return f"GetTokenInformation失败 err={ctypes.get_last_error()}"
        sid_ptr = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]
        count = ctypes.cast(sid_ptr + 1, ctypes.POINTER(ctypes.c_ubyte))[0]
        sub = ctypes.cast(sid_ptr + 8, ctypes.POINTER(ctypes.c_ulong))[count - 1]
        names = {0x1000: "Low", 0x2000: "Medium", 0x3000: "High",
                 0x4000: "System", 0x0000: "Untrusted"}
        return f"{names.get(sub, hex(sub))}(RID={sub:#x})"
    finally:
        kernel32.CloseHandle(token)


def main() -> int:
    W.co_init()
    W._register_class("TraySelfTest")
    hwnd = W.user32.CreateWindowExW(0, "TraySelfTest", "selftest", 0, 0, 0, 0, 0,
                                    None, None, W.kernel32.GetModuleHandleW(None), None)
    hicon = W.image_to_hicon(tray.tray_image(32))
    nid = NOTIFYICONDATAW()
    nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
    nid.hWnd = hwnd
    nid.uID = 7
    nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
    nid.uCallbackMessage = 0x8000 + 1
    nid.hIcon = hicon
    nid.szTip = "selftest"
    ctypes.set_last_error(0)
    ok = tray.shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
    err = ctypes.get_last_error()
    frozen = bool(getattr(sys, "frozen", False))
    line = (f"frozen={frozen} 完整性={integrity_level()} hwnd={hwnd:#x} hicon={hicon or 0:#x} "
            f"cbSize={nid.cbSize} add_ok={bool(ok)} err={err}")
    print(line)
    # 同时落盘，便于用别的启动方式（如资源管理器双击）后回来读结果
    try:
        out = os.path.join(os.environ.get("TEMP", "."), "traytest_result.txt")
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {line}\n")
    except Exception:
        pass
    if ok:
        time.sleep(0.3)
        tray.shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
