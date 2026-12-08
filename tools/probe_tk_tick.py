"""最小复现：Tk after() 循环 + 我们的分层窗口是否共存。"""
import os
import sys
import time
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image
from app import winapi as W

log = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tick_test.log")


def w(text):
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%H:%M:%S')} {text}\n")


w("start")
W.co_init()
root = tk.Tk()
root.withdraw()
w("tk created")
img = Image.new("RGBA", (120, 80), (40, 80, 200, 255))
lay = W.LayeredWindow(300, 300, 120, 80)
lay.present(img)
lay.show()
w("layer shown")

state = {"n": 0, "t0": time.time()}


def tick():
    state["n"] += 1
    if state["n"] % 20 == 0:
        w(f"tick {state['n']} elapsed={time.time() - state['t0']:.1f}s")
    if time.time() - state["t0"] < 6:
        root.after(30, tick)
    else:
        w(f"done ticks={state['n']}")
        lay.destroy()
        root.quit()


root.after(30, tick)
w("mainloop")
root.mainloop()
w(f"exited ticks={state['n']}")
