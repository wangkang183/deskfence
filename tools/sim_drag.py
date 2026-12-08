"""用 SendInput 发一条真实的鼠标拖拽（按下→移动→抬起）。

用法：python tools/sim_drag.py x1 y1 x2 y2 [steps] [ms]
走的是和手拖完全一样的输入通道，用于验证 OLE 拖放这类必须真实输入的功能。
"""
import ctypes
import sys
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT)]

    _anonymous_ = ("_u",)
    _fields_ = [("type", wintypes.DWORD), ("_u", _U)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]


def send_mouse(flags: int) -> None:
    inp = INPUT()
    inp.type = 0  # INPUT_MOUSE
    inp.mi = MOUSEINPUT(0, 0, 0, flags, 0, 0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def main() -> int:
    x1, y1, x2, y2 = (int(v) for v in sys.argv[1:5])
    steps = int(sys.argv[5]) if len(sys.argv) > 5 else 24
    delay = (int(sys.argv[6]) if len(sys.argv) > 6 else 18) / 1000.0

    user32.SetCursorPos(x1, y1)
    time.sleep(0.12)
    send_mouse(MOUSEEVENTF_LEFTDOWN)
    time.sleep(0.12)
    for i in range(1, steps + 1):
        user32.SetCursorPos(x1 + (x2 - x1) * i // steps, y1 + (y2 - y1) * i // steps)
        time.sleep(delay)
    time.sleep(0.35)  # 让目标窗口有机会处理 DragEnter
    send_mouse(MOUSEEVENTF_LEFTUP)
    time.sleep(0.25)
    print(f"拖动完成: ({x1},{y1}) -> ({x2},{y2}) steps={steps}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
