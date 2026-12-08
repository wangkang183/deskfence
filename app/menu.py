"""原生弹出菜单：分层窗口 + PIL 渲染 + 鼠标捕获（点外面自动关闭）。"""
from __future__ import annotations

from . import render
from . import winapi as W


class MenuWindow(W.LayeredWindow):
    def __init__(self, app, items: list[render.MenuItem], x: int, y: int):
        self.app = app
        self.items = items
        self.hover = -1
        self._closed = False
        w, h = render.menu_layout(items)
        self.menu_w, self.menu_h = w, h
        sw, sh = W.screen_size()
        x = max(4, min(int(x), sw - w - 6))
        y = max(4, min(int(y), sh - h - 6))
        super().__init__(x - render.PAD, y - render.PAD,
                         w + render.PAD * 2, h + render.PAD * 2, topmost=True)
        self._base, self._rects = render.render_menu(items, w)
        self.paint()
        self.show()
        self.capture()

    # ------------------------------------------------------------------
    def paint(self) -> None:
        img = self._base
        if self.hover >= 0:
            img = render.render_menu_hover(self.items, self.menu_w, self.hover, self._base)
        self.present(img)

    def _hit(self, cx: int, cy: int) -> int:
        for i, (x1, y1, x2, y2) in enumerate(self._rects):
            if x2 > x1 and x1 <= cx <= x2 and y1 <= cy <= y2:
                return i
        return -1

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.release_capture()
        self.app.on_menu_closed(self)
        self.destroy()

    def _swap(self, items: list[render.MenuItem]) -> None:
        """在同一个菜单窗口里换一套内容（配色 / 透明度用这种"下钻"而不是循环切换）。"""
        self.items = items
        w, h = render.menu_layout(items)
        sw, sh = W.screen_size()
        x = max(4, min(self.x + render.PAD, sw - w - 6))
        y = max(4, min(self.y + render.PAD, sh - h - 6))
        self.menu_w, self.menu_h = w, h
        self.resize_to(w + render.PAD * 2, h + render.PAD * 2)
        self.x, self.y = x - render.PAD, y - render.PAD
        self._base, self._rects = render.render_menu(items, w)
        self.hover = -1
        self.paint()

    # ------------------------------------------------------------------
    def on_message(self, msg: int, wp: int, lp: int):
        if msg in (W.WM_PAINT, W.WM_ERASEBKGND):
            return 0
        if msg == W.WM_MOUSEACTIVATE:
            return W.MA_NOACTIVATE
        if msg == W.WM_MOUSEMOVE:
            cx, cy = W.loword(lp), W.hiword(lp)
            idx = self._hit(cx, cy)
            if idx != self.hover:
                self.hover = idx
                self.paint()
            it = self.items[idx] if 0 <= idx < len(self.items) else None
            en = bool(it and it.enabled and not it.sep and not it.header)
            W.set_cursor("hand" if en else "arrow")
            return 0
        if msg == W.WM_LBUTTONUP:
            cx, cy = W.loword(lp), W.hiword(lp)
            idx = self._hit(cx, cy)
            if idx >= 0 and idx < len(self.items):
                it = self.items[idx]
                if it.submenu is not None and it.enabled:
                    # submenu 允许传 callable：菜单是树形嵌套的，直接构造会递归爆栈
                    sub = it.submenu() if callable(it.submenu) else it.submenu
                    self._swap(list(sub))
                    return 0
                if it.header:
                    return 0
                if it.enabled and not it.sep and it.action:
                    action = it.action
                    self.close()
                    self.app.post_action(action)
                    return 0
                if not it.enabled:
                    W.user32.MessageBeep(0)
                    return 0
            self.close()
            return 0
        if msg == W.WM_RBUTTONUP:
            self.close()
            return 0
        if msg == W.WM_CAPTURECHANGED:
            self.close()
            return 0
        if msg == W.WM_DESTROY:
            self._closed = True
            self.release_capture()
            self.app.on_menu_closed(self)
            return 0
        return None
