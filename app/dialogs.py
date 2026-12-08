"""深色风格 Tk 对话框：输入、确认、选项列表，以及轻量提示条。"""
from __future__ import annotations

import tkinter as tk

from . import render, theme
from . import winapi as W

BG = "#20242A"
BG_IN = "#15181D"
BG_HOVER = "#2B313A"
FG = "#E9EDF3"
SUB = "#98A1AE"
ACCENT = "#4E86E8"
ACCENT_HOT = "#5E93EE"
DANGER = "#D9574F"
BORDER = "#353C46"

FONT = ("Microsoft YaHei UI", 10)
FONT_B = ("Microsoft YaHei UI", 10, "bold")
FONT_T = ("Microsoft YaHei UI", 11, "bold")


class _Base(tk.Toplevel):
    def __init__(self, parent, title: str):
        super().__init__(parent)
        self.configure(bg=BG)
        self.title(title)
        self.resizable(False, False)
        self.result = None
        # 注意：主 root 是 withdraw 状态，用 transient 会让对话框一起被隐藏，所以不设 owner，
        # 改为 topmost + lift + 强制焦点。
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda e: self._cancel())
        self.attributes("-topmost", True)

    def _fill(self) -> None:
        self.update_idletasks()
        w = max(self.winfo_reqwidth(), 320)
        h = self.winfo_reqheight()
        left, top, right, bottom = W.work_area()
        x = left + (right - left - w) // 2
        y = top + (bottom - top - h) // 3
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _show_modal(self):
        self._fill()
        self.deiconify()
        self.lift()
        self.update()
        self.grab_set()
        self.focus_force()
        self.wait_window(self)
        return self.result

    def _cancel(self) -> None:
        self.result = None
        self.destroy()

    # ---- 控件
    def _title(self, text: str) -> tk.Label:
        lb = tk.Label(self, text=text, bg=BG, fg=FG, font=FONT_T, anchor="w",
                      justify="left", wraplength=420)
        lb.pack(fill="x", padx=22, pady=(18, 6))
        return lb

    def _body(self, text: str) -> tk.Label:
        lb = tk.Label(self, text=text, bg=BG, fg=SUB, font=FONT, anchor="w", justify="left",
                      wraplength=420)
        lb.pack(fill="x", padx=22, pady=(0, 10))
        return lb

    def _row(self) -> tk.Frame:
        f = tk.Frame(self, bg=BG)
        f.pack(fill="x", padx=22, pady=(6, 18))
        return f

    def _button(self, parent, text: str, cmd, primary: bool = False, danger: bool = False):
        bg = ACCENT if primary else (BG_HOVER if not danger else "#3A2422")
        fg = "#FFFFFF" if primary else (DANGER if danger else FG)
        hot = ACCENT_HOT if primary else ("#37302F" if danger else "#343B45")
        b = tk.Label(parent, text=text, bg=bg, fg=fg, font=FONT, padx=16, pady=6,
                     cursor="hand2")
        b.bind("<Button-1>", lambda e: cmd())
        b.bind("<Enter>", lambda e: b.configure(bg=hot))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        return b


class TextDialog(_Base):
    def __init__(self, parent, title: str, prompt: str, initial: str = "", ok_text: str = "确定"):
        super().__init__(parent, title)
        self._title(title)
        if prompt:
            self._body(prompt)
        wrap = tk.Frame(self, bg=BORDER)
        wrap.pack(fill="x", padx=22, pady=(0, 14))
        self.entry = tk.Entry(wrap, bg=BG_IN, fg=FG, insertbackground=FG, relief="flat",
                              font=("Microsoft YaHei UI", 10), bd=0)
        self.entry.pack(fill="x", padx=1, pady=1, ipady=6)
        self.entry.insert(0, initial)
        self.entry.select_range(0, "end")
        row = self._row()
        self._button(row, "取消", self._cancel).pack(side="right")
        self._button(row, ok_text, self._ok, primary=True).pack(side="right", padx=(0, 8))
        self.entry.bind("<Return>", lambda e: self._ok())
        self.entry.focus_set()

    def _ok(self) -> None:
        self.result = self.entry.get().strip()
        self.destroy()

    def run(self):
        return self._show_modal()


class ConfirmDialog(_Base):
    def __init__(self, parent, title: str, message: str, ok_text: str = "确定",
                 danger: bool = False):
        super().__init__(parent, title)
        self._title(title)
        self._body(message)
        row = self._row()
        self._button(row, "取消", self._cancel).pack(side="right")
        b = self._button(row, ok_text, self._ok, primary=not danger, danger=danger)
        b.pack(side="right", padx=(0, 8))

    def _ok(self) -> None:
        self.result = True
        self.destroy()

    def run(self) -> bool:
        return bool(self._show_modal())


class ChooseDialog(_Base):
    def __init__(self, parent, title: str, prompt: str, options: list[tuple[str, str]],
                 current: str | None = None):
        super().__init__(parent, title)
        self._title(title)
        if prompt:
            self._body(prompt)
        box = tk.Frame(self, bg=BG)
        box.pack(fill="x", padx=22, pady=(0, 8))
        for key, label in options:
            sel = key == current
            row = tk.Label(box, text=("● " if sel else "○ ") + label, bg=BG_HOVER if sel else BG,
                           fg=FG if sel else SUB, font=FONT, anchor="w", padx=12, pady=6,
                           cursor="hand2")
            row.pack(fill="x", pady=1)
            row.bind("<Button-1>", lambda e, k=key: self._pick(k))
            row.bind("<Enter>", lambda e, r=row: r.configure(bg=BG_HOVER))
            row.bind("<Leave>", lambda e, r=row, s=sel: r.configure(bg=BG_HOVER if s else BG))
        rowf = self._row()
        self._button(rowf, "取消", self._cancel).pack(side="right")

    def _pick(self, key: str) -> None:
        self.result = key
        self.destroy()

    def run(self):
        return self._show_modal()


def ask_text(parent, title: str, prompt: str = "", initial: str = "") -> str | None:
    dlg = TextDialog(parent, title, prompt, initial)
    return dlg.run()


def confirm(parent, title: str, message: str, ok_text: str = "确定",
            danger: bool = False) -> bool:
    dlg = ConfirmDialog(parent, title, message, ok_text, danger)
    return dlg.run()


def choose(parent, title: str, prompt: str, options: list[tuple[str, str]],
           current: str | None = None) -> str | None:
    dlg = ChooseDialog(parent, title, prompt, options, current)
    return dlg.run()


class Toast(W.LayeredWindow):
    """屏幕上方居中的轻提示（避免压住底部的格子）。"""

    def __init__(self, text: str):
        img = render.render_toast(text)
        left, top, right, bottom = W.work_area()
        x = left + (right - left - img.width) // 2
        y = top + int(56 * W.dpi_scale())
        super().__init__(x, y, img.width, img.height, topmost=True)
        self.present(img)
        self.show()

    def close(self) -> None:
        try:
            self.destroy()
        except Exception:
            pass
