"""桌格（DeskFence）入口。窗口模式下没有控制台，异常会写进 data/error.log。"""
from __future__ import annotations

import ctypes
import os
import sys
import traceback

FROZEN = bool(getattr(sys, "frozen", False))
# 源码运行：仓库目录；PyInstaller 打包后：exe 所在目录
ROOT = os.path.dirname(os.path.abspath(sys.executable if FROZEN else __file__))
if not FROZEN:
    sys.path.insert(0, ROOT)


def _log_path(name: str) -> str:
    base = os.path.join(ROOT, "data")
    try:
        os.makedirs(base, exist_ok=True)
        probe = os.path.join(base, ".writable")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("1")
        os.remove(probe)
    except OSError:
        base = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
                           "DeskFence")
        os.makedirs(base, exist_ok=True)
    return os.path.join(base, name)


LOG = _log_path("error.log")


def _log(exc_text: str) -> None:
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(exc_text + "\n")
    except Exception:
        pass


def _single_instance() -> bool:
    """同名互斥体，避免开两份格子。"""
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        handle = kernel32.CreateMutexW(None, 0, "Local\\DeskFence.SingleInstance")
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            return False
        globals()["_MUTEX"] = handle
        return True
    except Exception:
        return True


def _wake_running_instance() -> bool:
    """已经有一份在跑时，把"你在点我"这个消息转给它，让它自己冒出来。

    否则第二次双击快捷方式就是静默退出——桌面被别的窗口盖住时，
    用户会觉得"软件打不开"。
    """
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.FindWindowW.restype = ctypes.c_void_p
        user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
        user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                        ctypes.c_size_t, ctypes.c_ssize_t]
        hwnd = user32.FindWindowW("DeskFenceLayer", None)
        for _ in range(20):                     # 刚启动时窗口可能还没建好，稍等一下
            if hwnd:
                break
            ctypes.windll.kernel32.Sleep(50)
            hwnd = user32.FindWindowW("DeskFenceLayer", None)
        if not hwnd:
            return False
        user32.PostMessageW(hwnd, 0x8000 + 100, 0, 0)   # WM_APP_ACTIVATE
        return True
    except Exception:
        return False


def main() -> int:
    allow_multi = "--allow-multi" in sys.argv
    # 崩溃诊断：原生崩溃（访问越界等）也会留下栈信息
    try:
        import faulthandler
        _fault_log = open(_log_path("fatal.log"), "w", buffering=1, encoding="utf-8")
        faulthandler.enable(_fault_log)
    except Exception:
        pass
    if not allow_multi and not _single_instance():
        _wake_running_instance()
        return 0
    try:
        from app.app import App
        App(dev_topmost="--topmost" in sys.argv).run()
        return 0
    except Exception:
        text = traceback.format_exc()
        _log(text)
        try:
            sys.stderr.write(text)
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
