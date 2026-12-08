"""格子窗口：卡片渲染 + 鼠标交互（移动 / 缩放 / 折叠 / 滚动 / 内部拖拽 / 右键菜单）。"""
from __future__ import annotations

import os
import time

from . import icons, render, theme
from . import winapi as W
from .model import DATA_DIR, Fence

VK_SHIFT = 0x10
VK_CONTROL = 0x11

EDGE = render.px(12)      # 边缘抓取带宽度
CORNER = render.px(26)    # 四角抓取区（角落比边更常用，给大一点）
OUTSIDE = render.px(6)    # 允许从卡片外一点点开始抓
FOLD_W = render.px(40)
MENU_W = render.px(32)
DRAG_THRESHOLD = render.px(5)
SNAP_TOL = render.px(10)
DIM_TOL = render.px(8)

_DEBUG = os.environ.get("DESKFENCE_DEBUG") == "1"
_dbg_path = os.path.join(DATA_DIR, "drag.log")


def _d(msg: str) -> None:
    if not _DEBUG:
        return
    try:
        with open(_dbg_path, "a", encoding="utf-8") as f:
            f.write(f"{time.monotonic():.4f} {msg}\n")
    except Exception:
        pass


def display_name(path: str) -> str:
    name = os.path.basename(path.rstrip("\\/"))
    if os.path.isdir(path):
        return name
    base, ext = os.path.splitext(name)
    if ext.lower() in (".lnk", ".url"):
        return base
    return base if base else name


def key_down(vk: int) -> bool:
    return bool(W.user32.GetKeyState(vk) & 0x8000)


class FenceWindow(W.LayeredWindow):
    def __init__(self, app, fence: Fence):
        self.app = app
        self.fence = fence
        self.card_h = render.TITLE_H if fence.collapsed else fence.h
        self.view = render.CardView(w=fence.w, h=self.card_h, preset=fence.preset,
                                    title=fence.title, collapsed=fence.collapsed,
                                    alpha=float(app.state.options.get("card_alpha", 0.82)))
        super().__init__(fence.x - render.PAD, fence.y - render.PAD,
                         fence.w + render.PAD * 2, self.card_h + render.PAD * 2,
                         topmost=bool(getattr(app, "dev_topmost", False)),
                         accept_files=True)
        self.items: list[render.Item] = []
        self.hover = -1
        self.hover_title = False
        self.hover_fold = False
        self.hover_menu = False
        self.drag_over = False
        self.selected: set[int] = set()
        self.scroll = 0
        self.anim: tuple[float, float, float] | None = None  # (from, to, start)
        self.mode = "idle"
        self.press = (0, 0)
        self.geo0 = (fence.x, fence.y, fence.w, self.card_h)
        self.ghost: W.LayeredWindow | None = None
        self.ghost_text = ""
        self.pending_drag = -1
        self.drop_index = -1
        self.scroll_until = 0.0
        self.pressed_item = -1
        self.pressed_zone = ""
        self.hover_edge = ""
        self._tracking = False
        self.reload_items()
        self.paint()
        self.show()

    # ------------------------------------------------------------ 数据
    def reload_items(self) -> None:
        old = {it.path for it in self.items}
        items = []
        for p in self.fence.items:
            items.append(render.Item(path=p, name=display_name(p),
                                     icon=icons.get_icon(p, render.ICON),
                                     is_dir=os.path.isdir(p)))
        self.items = items
        if old and old != {it.path for it in items}:
            self.selected.clear()
        self.selected = {i for i in self.selected if i < len(items)}

    def target_h(self) -> int:
        return render.TITLE_H if self.fence.collapsed else self.fence.h

    def card_w(self) -> int:
        return self.fence.w

    # ------------------------------------------------------------ 绘制
    def paint(self) -> None:
        v = self.view
        v.w = self.fence.w
        v.h = self.card_h
        v.preset = self.fence.preset
        v.title = self.fence.title
        v.collapsed = self.fence.collapsed and abs(self.card_h - render.TITLE_H) < 2
        v.items = self.items
        v.scroll = self.scroll
        v.hover = self.hover
        v.selected = self.selected
        v.hover_title = self.hover_title
        v.hover_fold = self.hover_fold
        v.hover_menu = self.hover_menu
        v.drag_over = self.drag_over
        v.alpha = 1.0 if getattr(self.app, "_peek_opaque", False) else \
            float(self.app.state.options.get("card_alpha", 0.75))
        v.show_scroll = bool(self.hover >= 0 or self.hover_title
                             or time.monotonic() < self.scroll_until)
        v.pressed = self.pressed_item
        v.pressed_zone = self.pressed_zone
        v.edge_hint = self.hover_edge if self.mode == "idle" else (
            self.resize_edge if self.mode == "resize" else "")
        total = max(1, self.fence.h - render.TITLE_H)
        v.fold_t = 1.0 - max(0.0, min(1.0, (self.card_h - render.TITLE_H) / total))
        img = render.render_card(v)
        self.scroll = v.scroll
        ww, wh = v.w + render.PAD * 2, self.card_h + render.PAD * 2
        if (ww, wh) != (self.w, self.h):
            self.resize_to(ww, wh)
        self.x = self.fence.x - render.PAD
        self.y = self.fence.y - render.PAD
        _d(f"PAINT pos=({self.x},{self.y}) card_h={self.card_h} fence=({self.fence.x},{self.fence.y})")
        self.present(img)

    def invalidate(self) -> None:
        self.app.request_paint(self)

    # ------------------------------------------------------------ 折叠动画
    def toggle_fold(self) -> None:
        target = render.TITLE_H if not self.fence.collapsed else self.fence.h
        self.anim = (float(self.card_h), float(target), time.monotonic())
        self.fence.collapsed = not self.fence.collapsed
        self.app.state.touch()
        self.app.save_soon()

    def tick(self, now: float) -> bool:
        if not self.anim:
            return False
        frm, to, t0 = self.anim
        dur = 0.16
        t = min(1.0, (now - t0) / dur)
        e = 1 - (1 - t) ** 3  # ease-out cubic
        self.card_h = int(round(frm + (to - frm) * e))
        if t >= 1.0:
            self.card_h = int(to)
            self.anim = None
        self.paint()
        return True

    # ------------------------------------------------------------ 头像/命中
    def _to_card(self, x: int, y: int) -> tuple[int, int]:
        return x - render.PAD, y - render.PAD

    def _screen_pt(self, x: int, y: int) -> tuple[int, int]:
        """客户区坐标 → 屏幕坐标。

        拖动窗口时必须用屏幕坐标算位移：窗口自己会被移动，客户区坐标里
        含有「窗口已移动」的量，用它会和位移互相抵消，表现为来回抖。
        """
        return self.x + x, self.y + y

    def _in_fold(self, cx: int, cy: int) -> bool:
        return cy <= render.TITLE_H and cx >= self.fence.w - FOLD_W

    def _in_menu(self, cx: int, cy: int) -> bool:
        return cy <= render.TITLE_H and self.fence.w - FOLD_W - MENU_W <= cx < self.fence.w - FOLD_W

    def _edge_hit(self, cx: int, cy: int) -> str:
        """判断是否落在缩放热区：四角优先，其次四边。

        顶部一条留给标题栏拖动，所以左边只在下半部分生效。
        """
        if self.fence.collapsed or self.anim:
            return ""
        w, h = self.fence.w, self.card_h
        near_r = w - EDGE <= cx <= w + OUTSIDE
        near_l = -OUTSIDE <= cx <= EDGE and cy > render.TITLE_H
        near_b = h - EDGE <= cy <= h + OUTSIDE
        # 角落（右下 / 左下），抓取区比边更宽
        if cx >= w - CORNER and cy >= h - CORNER:
            return "se"
        if cx <= CORNER and cy >= h - CORNER:
            return "sw"
        if near_r and near_b:
            return "se"
        if near_l and near_b:
            return "sw"
        if near_r:
            return "e"
        if near_l:
            return "w"
        if near_b:
            return "s"
        return ""

    # ------------------------------------------------------------ 消息
    def on_message(self, msg: int, wp: int, lp: int):
        if msg in (W.WM_PAINT, W.WM_ERASEBKGND):
            return 0
        if msg == W.WM_MOUSEACTIVATE:
            return W.MA_NOACTIVATE
        if msg == W.WM_LBUTTONDOWN:
            self._on_down(W.loword(lp), W.hiword(lp))
            return 0
        if msg == W.WM_MOUSEMOVE:
            if not self._tracking:
                self._tracking = True
                W.track_leave(self.hwnd)
            self._on_move(W.loword(lp), W.hiword(lp))
            return 0
        if msg == W.WM_MOUSELEAVE:
            self._tracking = False
            if self.hover != -1 or self.hover_title or self.hover_fold \
                    or self.hover_menu or self.hover_edge:
                self.hover = -1
                self.hover_title = self.hover_fold = self.hover_menu = False
                self.hover_edge = ""
                self.invalidate()
            return 0
        if msg == W.WM_LBUTTONUP:
            self._on_up(W.loword(lp), W.hiword(lp))
            return 0
        if msg == W.WM_LBUTTONDBLCLK:
            self._on_dbl(W.loword(lp), W.hiword(lp))
            return 0
        if msg == W.WM_RBUTTONUP:
            self._on_right(W.loword(lp), W.hiword(lp))
            return 0
        if msg == W.WM_MOUSEWHEEL:
            self._on_wheel(wp)
            return 0
        if msg == W.WM_CAPTURECHANGED:
            # 捕获被外部打断（不是我们自己 release）：按当前模式收尾一次
            self.app.guides.hide()
            if self.mode in ("move", "resize"):
                mode = self.mode
                self.mode = "idle"
                self._finish_geometry(mode)
            elif self.mode == "drag":
                self.mode = "idle"
                self._drop_ghost()
            return 0
        if msg == W.WM_DESTROY:
            self._shutdown()
            return 0
        if msg == W.WM_SETCURSOR:
            self._sync_cursor()
            return 1
        return None

    def _shutdown(self) -> None:
        self._drop_ghost()

    # ------------------------------------------------------------ 光标
    CURSORS = {
        "e": "sizewe", "w": "sizewe", "s": "sizens",
        "se": "sizenwse", "sw": "sizenesw",
    }

    def _sync_cursor(self) -> None:
        """让光标随热区变化——没有这个提示，用户只能靠试才知道哪里能拖。"""
        if self.mode == "resize":
            W.set_cursor(self.CURSORS.get(self.resize_edge, "arrow"))
            return
        if self.mode == "drag":
            W.set_cursor("hand")
            return
        if self.mode in ("move", "title_press", "body_press"):
            W.set_cursor("sizeall")
            return
        sx, sy = W.get_cursor_pos()
        edge = self._edge_hit(*self._to_card(sx - self.x, sy - self.y))
        if edge:
            W.set_cursor(self.CURSORS.get(edge, "arrow"))
        elif self.hover_fold or self.hover_menu or self.hover >= 0:
            W.set_cursor("hand")
        elif self.hover_title:
            W.set_cursor("sizeall")   # 标题栏可以拖动整张卡片
        else:
            W.set_cursor("arrow")
        if edge != self.hover_edge:
            self.hover_edge = edge
            self.invalidate()

    # ------------------------------------------------------------ 按下
    def _on_down(self, x: int, y: int) -> None:
        cx, cy = self._to_card(x, y)
        # 允许从卡片外一小段开始抓（视觉上看，卡片边缘就是可抓的地方）
        if cx < -OUTSIDE or cy < -OUTSIDE or cx > self.fence.w + OUTSIDE \
                or cy > self.card_h + OUTSIDE:
            _d(f"DOWN({x},{y}) 落在阴影区，忽略")
            return
        self.press = self._screen_pt(x, y)   # 屏幕坐标，拖动时不会自我抵消
        self.geo0 = (self.fence.x, self.fence.y, self.fence.w, self.card_h)
        _d(f"DOWN({x},{y}) screen={self.press} fence=({self.fence.x},{self.fence.y}) "
           f"geo0={self.geo0}")
        self.capture()
        edge = self._edge_hit(cx, cy)
        if edge:
            self.mode = "resize_press"
            self.resize_edge = edge
            return
        if cy <= render.TITLE_H:
            if self._in_fold(cx, cy):
                self.mode = "fold_press"
                self.pressed_zone = "fold"
                self.invalidate()
            elif self._in_menu(cx, cy):
                self.mode = "menu_press"
                self.pressed_zone = "menu"
                self.invalidate()
            else:
                self.mode = "title_press"
                self.pressed_zone = "title"
            return
        idx = render.cell_at(self.view, cx, cy)
        self.pending_drag = idx
        if idx >= 0:
            ctrl = key_down(VK_CONTROL)
            if ctrl:
                # 只有按住 Ctrl 才是"多选"，选中的项会留高亮
                if idx in self.selected:
                    self.selected.discard(idx)
                else:
                    self.selected.add(idx)
                self.mode = "idle"
                self.invalidate()
            else:
                # 普通单击不留选中高亮：按下时给按下态，松手就打开，干净利落
                if self.selected:
                    self.selected.clear()
                self.mode = "item_press"
                self.pressed_item = idx
                self.invalidate()
            self.hover = idx
            return
        self.mode = "body_press"

    # ------------------------------------------------------------ 移动
    def _snap_axis(self, value: float, x_axis: bool):
        """把一个坐标吸附到工作区/其它格子的边缘或中线。

        返回 (吸附后的坐标, 参考线坐标)；没有可吸附对象时参考线为 None。
        """
        left, top, right, bottom = W.work_area()
        if not self.app.state.options.get("snap", True):
            return int(round(value)), None
        w, h = self.fence.w, self.card_h
        if x_axis:
            cands = [(left, left), (right - w, right)]
            for o in self.app.windows.values():
                if o is self:
                    continue
                ox, ow = o.fence.x, o.fence.w
                cands += [(ox, ox), (ox + ow, ox + ow), (ox - w, ox), (ox + ow - w, ox + ow),
                          (ox + ow / 2 - w / 2, ox + ow / 2)]
        else:
            cands = [(top, top), (bottom - h, bottom)]
            for o in self.app.windows.values():
                if o is self:
                    continue
                oy, oh = o.fence.y, o.card_h
                cands += [(oy, oy), (oy + oh, oy + oh), (oy - h, oy), (oy + oh - h, oy + oh),
                          (oy + oh / 2 - h / 2, oy + oh / 2)]
        best = None
        for target, guide in cands:
            dist = abs(value - target)
            if dist <= SNAP_TOL and (best is None or dist < best[0]):
                best = (dist, target, guide)
        if best is None:
            return int(round(value)), None
        return int(round(best[1])), int(round(best[2]))

    def _on_move(self, x: int, y: int) -> None:
        cx, cy = self._to_card(x, y)
        sx, sy = self._screen_pt(x, y)
        dx, dy = sx - self.press[0], sy - self.press[1]
        far = abs(dx) > DRAG_THRESHOLD or abs(dy) > DRAG_THRESHOLD

        if self.mode == "title_press" and far:
            self.mode = "move"
        elif self.mode == "body_press" and far:
            self.mode = "move"
        elif self.mode == "resize_press" and far:
            self.mode = "resize"
        elif self.mode == "item_press" and far and self.pending_drag >= 0:
            self.mode = "drag"
            self._start_ghost()

        if self.mode == "move":
            gx, gy, _, _ = self.geo0
            nx, vx = self._snap_axis(gx + dx, True)
            ny, vy = self._snap_axis(gy + dy, False)
            self.fence.x, self.fence.y = nx, ny
            _d(f"MOVE dx={dx} dy={dy} -> fence=({nx},{ny}) guide=({vx},{vy})")
            self.app.guides.show(vx, vy)
            # 交给主循环按帧合并提交；鼠标消息可能高达 200+Hz，逐条提交会让画面落后于窗口位置
            self.app.request_move(self)
            return
        if self.mode == "resize":
            gx, gy, gw, gh = self.geo0
            edge = self.resize_edge
            left, top, right, bottom = W.work_area()
            fx, fy, fw, fh = gx, gy, gw, gh
            vx = vy = None
            if "e" in edge:
                fw, hit = self._snap_dim(gw + dx, True)
                if hit is not None:
                    vx = fx + fw
            if "w" in edge:
                fw, hit = self._snap_dim(gw - dx, True)
                fx = gx + gw - fw
                if hit is not None:
                    vx = fx
            if "s" in edge:
                fh, hit = self._snap_dim(gh + dy, False)
                if hit is not None:
                    vy = fy + fh
            # 不许把格子拖出工作区
            fx = max(left, fx)
            fy = max(top, fy)
            fw = min(max(render.MIN_W, fw), right - fx)
            fh = min(max(render.MIN_H, fh), bottom - fy)
            self.fence.x, self.fence.y = int(fx), int(fy)
            self.fence.w, self.card_h = int(fw), int(fh)
            self.fence.h = self.card_h
            _d(f"RESIZE edge={edge} dx={dx} dy={dy} -> ({fx},{fy},{fw},{fh})")
            self.app.guides.show(vx, vy)
            self.paint()
            return
        if self.mode == "drag":
            self.app.request_move(self)
            target, idx = self._drop_target_at(x, y)
            if target is not None and target is not self:
                if not target.drag_over:
                    target.drag_over = True
                    target.invalidate()
            for other in self.app.windows.values():
                if other is not self and other is not target and other.drag_over:
                    other.drag_over = False
                    other.invalidate()
            if idx != self.drop_index:
                self.drop_index = idx
            return
        if self.mode in ("title_press", "body_press", "item_press", "fold_press", "menu_press"):
            return

        # 悬停态
        hover_fold = self._in_fold(cx, cy)
        hover_menu = self._in_menu(cx, cy)
        hover_title = cy <= render.TITLE_H
        idx = -1 if hover_title else render.cell_at(self.view, cx, cy)
        changed = (idx != self.hover or hover_fold != self.hover_fold
                   or hover_menu != self.hover_menu or hover_title != self.hover_title)
        self.hover = idx
        self.hover_fold = hover_fold
        self.hover_menu = hover_menu
        self.hover_title = hover_title
        edge = self._edge_hit(cx, cy)
        if edge != self.hover_edge:
            self.hover_edge = edge
            changed = True
        if changed:
            self.invalidate()

    # ------------------------------------------------------------ 抬起
    def _on_up(self, x: int, y: int) -> None:
        cx, cy = self._to_card(x, y)
        mode = self.mode
        _d(f"UP({x},{y}) mode={mode} fence=({self.fence.x},{self.fence.y}) "
           f"press={self.press}")
        # 先置 idle 再释放捕获：release 会同步触发 WM_CAPTURECHANGED，
        # 否则收尾逻辑会被执行两次（第二次还带错的模式）
        self.mode = "idle"
        self.release_capture()
        if mode == "fold_press":
            if self._in_fold(cx, cy):
                self.toggle_fold()
        elif mode == "menu_press":
            if self._in_menu(cx, cy):
                self.app.show_fence_menu(self, W.get_cursor_pos())
        elif mode in ("move", "resize"):
            self._finish_geometry(mode)
        elif mode == "drag":
            self._finish_drag(x, y)
        self.app.guides.hide()
        self.pending_drag = -1
        self.pressed_item = -1
        self.pressed_zone = ""
        self.paint()

    def _finish_geometry(self, mode: str) -> None:
        before = (self.fence.x, self.fence.y, self.fence.w, self.card_h)
        # 移动和调整大小都在拖动过程中实时吸附过了，松手不再二次吸附，
        # 否则用户拖到 300px 会被"啪"地吸到 288，感觉像被人抢了尺寸。
        _d(f"FINISH mode={mode} before={before} after="
           f"({self.fence.x},{self.fence.y},{self.fence.w},{self.card_h})")
        self.app.state.touch()
        # 立刻落盘：延迟写入在"关机/注销/强杀"这类场景会丢掉最后一次摆放
        self.app.state.save(force=True)
        self.paint()

    def _snap_dim(self, value: float, horizontal: bool) -> tuple[int, int | None]:
        """尺寸吸附：宽吸到整列、高吸到整行（容差小，且是实时进行的，看得见、可以拖过去）。

        返回 (吸附后的尺寸, 命中时的参考线坐标)；没命中参考线为 None。
        """
        floor = render.MIN_W if horizontal else render.MIN_H
        value = max(floor, value)
        if not self.app.state.options.get("snap", True):
            return int(round(value)), None
        if horizontal:
            cols = max(1, round((value - render.PAD_X * 2) / render.CELL_W))
            ideal = render.PAD_X * 2 + cols * render.CELL_W
        else:
            rows = max(1, round((value - render.TITLE_H - render.px(6)) / render.CELL_H))
            ideal = render.TITLE_H + render.px(6) + rows * render.CELL_H
        if abs(value - ideal) <= DIM_TOL:
            return ideal, ideal
        return int(round(value)), None

    def fit_size(self) -> None:
        """按内容自动贴合：列数取最接近当前宽度的整数列，行数正好放下所有条目。"""
        cols = max(1, min(6, round((self.fence.w - render.PAD_X * 2) / render.CELL_W)))
        n = max(1, len(self.items))
        rows = -(-n // cols)
        self.fence.w = render.PAD_X * 2 + cols * render.CELL_W
        self.card_h = render.TITLE_H + render.px(6) + rows * render.CELL_H
        self.fence.h = self.card_h
        self.app.state.touch()
        self.app.state.save(force=True)
        self.paint()

    def _on_dbl(self, x: int, y: int) -> None:
        cx, cy = self._to_card(x, y)
        # 双击边缘 = 自动贴合内容（想调回"刚好放下"的时候很好用）
        if self._edge_hit(cx, cy):
            self.mode = "idle"
            self.app.guides.hide()
            self.fit_size()
            self.app.toast("已按内容调整大小")
            return
        if cy <= render.TITLE_H and not self._in_menu(cx, cy):
            self.toggle_fold()
            return
        idx = render.cell_at(self.view, cx, cy)
        if idx >= 0:
            path = self.items[idx].path
            self.app.defer(lambda: self.app.open_item(path))
        self.paint()

    def _on_right(self, x: int, y: int) -> None:
        cx, cy = self._to_card(x, y)
        # 卡片外面的阴影区不该弹格子菜单——把右键还给桌面，弹系统菜单
        if cx < 0 or cy < 0 or cx > self.fence.w or cy > self.card_h:
            sx, sy = self._screen_pt(x, y)
            self.app.defer(lambda: W.show_desktop_context_menu(sx, sy))
            return
        pos = W.get_cursor_pos()
        idx = -1 if cy <= render.TITLE_H else render.cell_at(self.view, cx, cy)
        if idx >= 0:
            # 右键不再偷偷选中条目（之前会留下一圈高亮，像"点过之后有特效"）。
            # 只有在已经 Ctrl 多选的情况下，才针对整批出菜单。
            indices = sorted(self.selected) if idx in self.selected else [idx]
            self.app.show_item_menu(self, indices, pos)
        else:
            self.app.show_fence_menu(self, pos)

    def _on_wheel(self, wp: int) -> None:
        delta = W.GET_WHEEL_DELTA(wp)
        if self.fence.collapsed:
            return
        step = render.CELL_H if abs(delta) >= 120 else render.px(40)
        self.scroll -= (delta / 120.0) * step
        self.scroll_until = time.monotonic() + 1.2
        self.invalidate()

    # ------------------------------------------------------------ 拖拽
    def _start_ghost(self) -> None:
        n = len(self.selected) if self.selected else 1
        if n > 1:
            self.ghost_text = f"移动 {n} 个项目"
        else:
            idx = self.pending_drag if self.pending_drag >= 0 else 0
            name = self.items[idx].name if idx < len(self.items) else ""
            self.ghost_text = render.ellipsis(name, render.font(False, render.px(13)), render.px(220))
        img = render.render_ghost(self.ghost_text)
        mx, my = W.get_cursor_pos()
        self.ghost = W.LayeredWindow(mx + render.px(14), my + render.px(10),
                                     img.width, img.height, topmost=True)
        self.ghost.present(img)
        self.ghost.show()

    def ghost_follow(self) -> None:
        if not self.ghost:
            return
        mx, my = W.get_cursor_pos()
        self.ghost.move_to(mx + render.px(14), my + render.px(10))

    def _drop_ghost(self) -> None:
        if self.ghost:
            self.ghost.destroy()
            self.ghost = None

    def _drop_target_at(self, x: int, y: int):
        # 用消息里的坐标算屏幕点，不依赖真实光标位置（测试里也能用）
        mx, my = self._screen_pt(x, y)
        for other in self.app.windows.values():
            fx, fy = other.fence.x, other.fence.y
            if fx <= mx <= fx + other.fence.w and fy <= my <= fy + other.card_h:
                cx, cy = mx - fx, my - fy
                return other, render.cell_at(other.view, cx, cy)
        return None, -1

    def _drag_paths(self) -> list[str]:
        """本次拖拽涉及哪些条目：有 Ctrl 多选就整批，否则就是按下的那一个。"""
        if self.selected:
            idxs = sorted(self.selected)
        elif self.pending_drag >= 0:
            idxs = [self.pending_drag]
        else:
            idxs = []
        return [self.items[i].path for i in idxs if 0 <= i < len(self.items)]

    def _finish_drag(self, x: int, y: int) -> None:
        self._drop_ghost()
        for w in self.app.windows.values():
            if w.drag_over:
                w.drag_over = False
                w.invalidate()
        paths = self._drag_paths()
        if not paths:
            return
        target, idx = self._drop_target_at(x, y)
        if target is self:
            # 同格内重新排序
            if len(paths) == 1 and idx >= 0:
                p = paths[0]
                if p in self.fence.items:
                    cur = self.fence.items.index(p)
                    if idx != cur:
                        self.fence.items.pop(cur)
                        self.fence.items.insert(min(idx, len(self.fence.items)), p)
                        self.app.state.touch()
                        self.app.save_soon()
            self.selected.clear()
            self.reload_items()
            return
        if target is not None:
            self.app.move_items_to(paths, target.fence, idx)
        else:
            self.app.detach_items(paths)
        self.selected.clear()
        self.reload_items()

    # ------------------------------------------------------------ 外部拖放
    def on_drop_files(self, paths: list[str]) -> None:
        """资源管理器/桌面把文件拖到格子上（WS_EX_ACCEPTFILES → WM_DROPFILES）。

        和腾讯桌面整理一样的路子：不依赖 OLE，任何拖拽源都能送达。
        """
        _d(f"DROP {len(paths)} 个 -> {self.fence.title}: {[os.path.basename(p) for p in paths[:3]]}")
        self.app.defer(lambda: self.app.attach_paths(self.fence, list(paths)))

    def on_session_end(self) -> None:
        """系统要关机/注销了：把当前几何立刻写盘，别让用户白摆一次。"""
        try:
            self.app.state.touch()
            self.app.state.save(force=True)
        except Exception:
            pass

    def on_activate(self) -> None:
        """用户又点了一次快捷方式：让主控把格子冒出来。"""
        self.app.defer(self.app.peek)

    # 旧版本用过的 OLE 悬停高亮回调，保留接口以免外部调用报错
    def _on_hover(self, active: bool) -> None:
        self.drag_over = active
