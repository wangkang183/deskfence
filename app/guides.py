"""对齐参考线：拖动格子时显示它和别的格子/工作区对齐的位置。

只用两条极窄的分层窗口（竖线、横线），位置随吸附结果移动，
不做全屏位图，开销可以忽略。
"""
from __future__ import annotations

from . import render
from . import winapi as W


class Guides:
    def __init__(self) -> None:
        self._v = None
        self._h = None

    # ------------------------------------------------------------------
    def _ensure(self, vertical: bool):
        sw, sh = W.screen_size()
        if vertical:
            if self._v is None:
                img = render.render_guide(sh, vertical=True)
                win = W.LayeredWindow(0, 0, img.width, img.height)
                win.present(img)
                self._v = win
            return self._v
        if self._h is None:
            img = render.render_guide(sw, vertical=False)
            win = W.LayeredWindow(0, 0, img.width, img.height)
            win.present(img)
            self._h = win
        return self._h

    def show(self, vx: int | None, vy: int | None) -> None:
        thick = render.px(5)
        if vx is None:
            if self._v is not None:
                self._v.hide()
        else:
            win = self._ensure(True)
            win.move_to(int(vx) - thick // 2, 0)
            if not win.visible:
                win.show()

        if vy is None:
            if self._h is not None:
                self._h.hide()
        else:
            win = self._ensure(False)
            win.move_to(0, int(vy) - thick // 2)
            if not win.visible:
                win.show()

    def hide(self) -> None:
        for win in (self._v, self._h):
            if win is not None and win.visible:
                win.hide()

    def destroy(self) -> None:
        for win in (self._v, self._h):
            if win is not None:
                try:
                    win.destroy()
                except Exception:
                    pass
        self._v = self._h = None
