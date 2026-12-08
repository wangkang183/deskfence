"""桌格主程序：状态、窗口、托盘、同步、菜单动作。"""
from __future__ import annotations

import os
import math
import shutil
import sys
import time
import tkinter as tk
import traceback

from . import dialogs, icons, model, render, scan, theme
from . import winapi as W
from .fence import FenceWindow
from .guides import Guides
from .menu import MenuWindow
from .model import RULES, RULE_KEYS, Fence, State, match_rule
from .tray import Tray

APP_NAME = "桌格"
TRAY_TOGGLE = 1
TRAY_NEW = 2
TRAY_AUTO = 3
TRAY_SYNC = 4
TRAY_OPACITY = 5
TRAY_ICONS = 6
TRAY_STARTUP = 7
TRAY_DATA = 8
TRAY_QUIT = 9

DEBUG = os.environ.get("DESKFENCE_DEBUG") == "1"
FRAME_MS = 16  # 主循环节拍：约 60fps；拖动位移和动画都按这一节拍提交，避免超过刷新率


def log_info(msg: str) -> None:
    """常驻的启动/关键事件日志：出问题时用户把这个文件发过来就能定位环境。"""
    try:
        path = os.path.join(model.DATA_DIR, "app.log")
        if os.path.exists(path) and os.path.getsize(path) > 200_000:
            os.replace(path, path + ".old")
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except Exception:
        pass


def dbg(msg: str) -> None:
    if not DEBUG:
        return
    try:
        os.makedirs(model.DATA_DIR, exist_ok=True)
        with open(os.path.join(model.DATA_DIR, "debug.log"), "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


class App:
    def __init__(self, dev_topmost: bool = False) -> None:
        W.co_init()
        self.dev_topmost = dev_topmost
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title(APP_NAME)
        self.state = State.load()
        self.windows: dict[str, FenceWindow] = {}
        self.current_menu: MenuWindow | None = None
        self.toast_win: dialogs.Toast | None = None
        self._actions: dict[str, object] = {}
        self._seq = 0
        self._paint: set[FenceWindow] = set()
        self._moves: set[FenceWindow] = set()
        self.guides = Guides()
        self._deferred: list = []
        self._save_at = 0.0
        self._quitting = False
        self._icons_hidden = False
        self._icons_were_visible = True
        self._peek_opaque = False
        self._hidden = bool(self.state.options.get("hidden"))

        # 先把桌面文件分配进格子（不依赖窗口），再建窗口，避免闪烁
        self._clamp_fences()
        self.sync_state(repaint=False)
        if self.state.options.get("fit_on_first_run", True):
            self._fit_heights()
            self.state.options["fit_on_first_run"] = False
            self.state.touch()
        for f in self.state.fences:
            win = self._create_window(f)
            dbg(f"window {f.title} hwnd={win.hwnd:#x}")

        self.tray = Tray(self, log=dbg)
        self.tray.start()
        # 程序被挪过位置的话，注册表里那条开机自启命令会失效，顺手修掉
        if W.heal_autostart():
            dbg(f"autostart 命令已更新为 {W._startup_command()}")
        # 老版本是用隐藏 DefView 的方式接管桌面，会把桌面右键一起弄没；
        # 这里先保证 DefView 活着，再按 HideIcons 决定图标藏不藏。
        W.ensure_defview_visible()
        if not self._apply_takeover(bool(self.state.options.get("hide_desktop_icons", True)),
                                    quiet=True):
            # 开机自启时我们可能比资源管理器先起来，等它一会儿
            self.root.after(1500, lambda: self._retry_takeover(16))
        dbg(f"tray icon added={self.tray.add_ok} integrity={W.integrity_level()} "
            f"frozen={getattr(sys, 'frozen', False)} autostart={W.autostart_enabled()}")
        log_info(f"启动 frozen={bool(getattr(sys, 'frozen', False))} "
                 f"integrity={W.integrity_level()} tray={self.tray.add_ok} "
                 f"autostart={W.autostart_enabled()} "
                 f"data={model.DATA_DIR} fences={len(self.state.fences)}")
        if not self.tray.add_ok:
            # 托盘被系统/安全软件挡掉时，保证用户知道还能怎么操作
            self.defer(lambda: self.toast("托盘图标被系统拦截，可用格子右键菜单操作"))
        self._refresh_tray_menu()
        if self._hidden:
            self.hide_all()
        self.state.save(force=True)
        self.root.after(FRAME_MS, self._tick)
        self.root.after(int(float(self.state.options.get("sync_seconds", 2.5)) * 1000),
                        self._sync_timer)
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

    # ------------------------------------------------------------ 窗口
    def _create_window(self, f: Fence) -> FenceWindow:
        win = FenceWindow(self, f)
        self.windows[f.id] = win
        if self._hidden:
            win.hide()
        return win

    def _clamp_fences(self) -> None:
        """只做「救回来」的修正：格子完全跑到屏幕外才拉回来，尺寸不合理才纠正。

        早期版本是个不留情的 clamp（y 不许超过 bottom-40），
        结果用户把格子放在靠下位置，重启就被挪走了——看起来就像"位置被重置"。
        """
        left, top, right, bottom = W.work_area()
        for f in self.state.fences:
            f.w = max(render.MIN_W, min(f.w, right - left))
            f.h = max(render.MIN_H, min(f.h, bottom - top))
            # 只保证左上角还在工作区里、且至少露出一截，不强行归位
            if f.x + f.w < left + 40 or f.x > right - 40:
                f.x = max(left, min(f.x, right - f.w - 8))
            if f.y + f.h < top + 40 or f.y > bottom - 40:
                f.y = max(top, min(f.y, bottom - 48))
        self.state.touch()

    def _fit_heights(self) -> None:
        """首次运行：每个格子高度收到刚好放得下内容，并沿工作区底部对齐排列。"""
        left, top, right, bottom = W.work_area()
        if not self.state.fences:
            return
        gap = 26
        max_h = bottom - top - 120
        base_y = bottom - 24
        row_max = 0
        x = left + 24
        for f in self.state.fences:
            cols = max(1, (f.w - render.PAD_X * 2) // render.CELL_W)
            rows = max(1, math.ceil(len(f.items) / cols))
            h = render.TITLE_H + render.px(6) + rows * render.CELL_H + render.px(8)
            h = max(render.MIN_H, min(h, max_h))
            if x + f.w > right - 12:
                base_y -= row_max + gap
                row_max = 0
                x = left + 24
            f.h = h
            f.x = x
            f.y = max(top + 12, base_y - h)
            row_max = max(row_max, h)
            x += f.w + gap
        self.state.touch()

    # ------------------------------------------------------------ 绘制调度
    def request_paint(self, win: FenceWindow) -> None:
        self._paint.add(win)

    def request_move(self, win: FenceWindow) -> None:
        """拖动时把位移攒起来，一帧只提交一次，避免超过显示刷新率导致画面滞后。"""
        self._moves.add(win)

    def _flush_moves(self) -> None:
        if not self._moves:
            return
        batch = list(self._moves)
        self._moves.clear()
        for win in batch:
            if not getattr(win, "hwnd", None):
                continue
            try:
                win.move_to(win.fence.x - render.PAD, win.fence.y - render.PAD)
                if win.mode == "drag":
                    win.ghost_follow()
            except Exception:
                traceback.print_exc()
        dbg("FLUSH " + " ".join(f"{id(w) & 0xffff:x}->({w.x},{w.y})" for w in batch))

    def _flush_paint(self) -> None:
        if not self._paint:
            return
        batch = list(self._paint)
        self._paint.clear()
        for win in batch:
            if not getattr(win, "hwnd", None):
                continue
            try:
                win.paint()
            except Exception:
                traceback.print_exc()

    def refresh_all(self) -> None:
        for win in self.windows.values():
            win.reload_items()
            win.invalidate()

    def arrange_fences(self) -> None:
        """把所有格子排成整齐的网格：等间距、按行折行、左上对齐。"""
        left, top, right, bottom = W.work_area()
        gap = render.px(24)
        margin_x = render.px(32)
        margin_y = render.px(40)
        x = left + margin_x
        y = top + margin_y
        row_h = 0
        for f in self.state.fences:
            if x + f.w > right - margin_x and x > left + margin_x:
                x = left + margin_x
                y += row_h + gap
                row_h = 0
            f.x, f.y = x, y
            row_h = max(row_h, f.h)
            x += f.w + gap
        self.state.touch()
        self.state.save()
        self.refresh_all()
        self.toast("已整齐排布")

    # ------------------------------------------------------------ 主循环
    def defer(self, fn) -> None:
        """从窗口消息 / COM 回调里投递任务：只入队，Tk 里执行（避免 Tk 重入崩溃）。"""
        self._deferred.append(fn)

    def _run_deferred(self) -> None:
        if not self._deferred:
            return
        batch = self._deferred
        self._deferred = []
        for fn in batch:
            try:
                fn()
            except Exception:
                traceback.print_exc()

    def _tick(self) -> None:
        if self._quitting:
            return
        self._ticks = getattr(self, "_ticks", 0) + 1
        if DEBUG and self._ticks % 40 == 1:
            dbg(f"tick {self._ticks}")
        stop_flag = os.path.join(model.DATA_DIR, "stop.flag")
        if os.path.exists(stop_flag):
            try:
                os.remove(stop_flag)
            except OSError:
                pass
            self.quit()
            return
        now = time.monotonic()
        for win in list(self.windows.values()):
            if win.anim:
                try:
                    win.tick(now)
                except Exception:
                    traceback.print_exc()
            if getattr(win, "scroll_until", 0) and now > win.scroll_until:
                win.scroll_until = 0.0
                win.invalidate()
        self._flush_moves()
        self._flush_paint()
        self._run_deferred()
        if self._save_at and now >= self._save_at:
            self._save_at = 0.0
            self.state.save()
        self._drain_tray()
        self.root.after(FRAME_MS, self._tick)

    def save_soon(self) -> None:
        self._save_at = time.monotonic() + 0.5

    def _sync_timer(self) -> None:
        if self._quitting:
            return
        try:
            self.sync_state()
        except Exception:
            traceback.print_exc()
        interval = int(float(self.state.options.get("sync_seconds", 2.5)) * 1000)
        self.root.after(max(800, interval), self._sync_timer)

    # ------------------------------------------------------------ 同步
    def _pick_fence(self, path: str) -> Fence | None:
        """给桌面上的新文件挑一个归属格子。

        注意：哪怕关了自动整理，也要给个落点——桌面图标被接管后，
        没进格子的文件等于从桌面上消失了。
        """
        inbox = next((f for f in self.state.fences if f.rule == "none"), None)
        if not self.state.options.get("auto_classify", True):
            return inbox or (self.state.fences[0] if self.state.fences else None)
        for f in self.state.fences:
            if f.rule in ("none", "all"):
                continue
            if match_rule(f.rule, path):
                return f
        return inbox or (self.state.fences[0] if self.state.fences else None)

    def _inbox(self, exclude: Fence | None = None) -> Fence | None:
        """「中转站」：没有规则归属、或从格子移出来的东西都放这儿，保证不会凭空消失。"""
        for f in self.state.fences:
            if f.rule == "none" and f is not exclude:
                return f
        for f in self.state.fences:
            if f is not exclude:
                return f
        return None

    def sync_state(self, repaint: bool = True, initial: bool = False) -> set[str]:
        entries = scan.scan()
        current = {e.path for e in entries}
        changed: set[str] = set()
        # 只在「文件真的没了」时才移除；拖进来的外部程序/快捷方式（不在桌面目录里）
        # 必须留着，不能被同步当成野项清掉
        for f in self.state.fences:
            keep = [p for p in f.items if os.path.exists(p)]
            if len(keep) != len(f.items):
                f.items[:] = keep
                changed.add(f.id)
                self.state.touch()
        for p in list(self.state.ignored):
            if not os.path.exists(p):
                self.state.ignored.discard(p)
                self.state.touch()
        assigned = self.state.all_items()
        for e in entries:
            if e.path in assigned or e.path in self.state.ignored:
                continue
            f = self._pick_fence(e.path)
            if f is None:
                continue
            f.items.insert(0, e.path)
            changed.add(f.id)
            self.state.touch()
        if changed and repaint:
            for fid in changed:
                win = self.windows.get(fid)
                if win:
                    win.reload_items()
                    win.invalidate()
        return changed

    def _drain_tray(self) -> None:
        while True:
            try:
                kind, value = self.tray.cmds.get_nowait()
            except Exception:
                return
            try:
                if kind == "click":
                    self.toggle_hidden()
                elif kind == "menu":
                    self._on_tray_menu(int(value))
            except Exception:
                traceback.print_exc()

    def _on_tray_menu(self, cmd: int) -> None:
        if cmd == TRAY_TOGGLE:
            self.toggle_hidden()
        elif cmd == TRAY_NEW:
            self.new_fence()
        elif cmd == TRAY_AUTO:
            self.toggle_auto_classify()
        elif cmd == TRAY_SYNC:
            self.sync_state()
            self.refresh_all()
            self.toast("已从桌面同步")
        elif cmd == TRAY_OPACITY:
            self.cycle_opacity()
        elif cmd == TRAY_ICONS:
            self.toggle_system_icons()
        elif cmd == TRAY_STARTUP:
            self.toggle_autostart()
        elif cmd == TRAY_DATA:
            os.startfile(model.DATA_DIR) if os.path.isdir(model.DATA_DIR) else None
        elif cmd == TRAY_QUIT:
            self.quit()

    # ------------------------------------------------------------ 开关（托盘和右键菜单共用）
    def toggle_auto_classify(self) -> None:
        self.state.options["auto_classify"] = not self.state.options.get("auto_classify", True)
        self.state.touch()
        self.state.save()
        self._refresh_tray_menu()
        self.toast("自动整理：" + ("已开启" if self.state.options["auto_classify"] else "已关闭"))
        if self.state.options["auto_classify"]:
            self.sync_state()

    def toggle_autostart(self) -> None:
        enabled = W.autostart_enabled()
        ok = W.set_autostart(not enabled)
        self._refresh_tray_menu()
        self.toast(("开机自启：" + ("已开启" if not enabled else "已关闭")) if ok else "设置失败")

    def _refresh_tray_menu(self) -> None:
        auto = bool(self.state.options.get("auto_classify", True))
        alpha = float(self.state.options.get("card_alpha", 0.82))
        spec = [
            (TRAY_TOGGLE, "显示格子" if self._hidden else "隐藏格子", True, False),
            (TRAY_NEW, "新建格子", True, False),
            ("-",),
            (TRAY_AUTO, "自动整理新文件", True, auto),
            (TRAY_SYNC, "立即从桌面同步", True, False),
            (TRAY_OPACITY, f"透明度：{theme.opacity_name(alpha)}", True, False),
            ("-",),
            (TRAY_ICONS, "隐藏系统桌面图标", True, self._icons_hidden),
            (TRAY_STARTUP, "开机自启", True, bool(W.autostart_enabled())),
            (TRAY_DATA, "打开数据目录", True, False),
            ("-",),
            (TRAY_QUIT, "退出", True, False),
        ]
        try:
            self.tray.set_menu(spec)
        except Exception:
            pass

    # ------------------------------------------------------------ 提示
    def toast(self, text: str) -> None:
        """注意：可能从消息回调里调用，一律投递到主循环再造窗口。"""
        self.defer(lambda: self._toast_now(text))

    def _toast_now(self, text: str) -> None:
        try:
            if self.toast_win:
                self.toast_win.close()
            self.toast_win = dialogs.Toast(text)
            self.root.after(2200, self._close_toast, self.toast_win)
        except Exception:
            traceback.print_exc()

    def _close_toast(self, win) -> None:
        try:
            if win is self.toast_win:
                win.close()
                self.toast_win = None
        except Exception:
            pass

    # ------------------------------------------------------------ 动作注册
    def _mk(self, fn) -> str:
        key = f"a{self._seq}"
        self._seq += 1
        self._actions[key] = fn
        return key

    def post_action(self, key: str) -> None:
        fn = self._actions.pop(key, None)
        if fn is None:
            return

        def _run():
            try:
                fn()
            except Exception:
                traceback.print_exc()
        self.defer(_run)

    def _mi(self, label: str, fn=None, *, checked: bool = False, enabled: bool = True,
            danger: bool = False, shortcut: str = "", swatch=None, header: bool = False,
            submenu=None):
        return render.MenuItem(label=label, action=(self._mk(fn) if (fn and enabled) else ""),
                               checked=checked, enabled=enabled, danger=danger,
                               shortcut=shortcut, swatch=swatch, header=header,
                               submenu=submenu)

    @staticmethod
    def _sep():
        return render.MenuItem(sep=True)

    # ------------------------------------------------------------ 菜单
    def show_menu(self, items: list, pos: tuple[int, int]) -> None:
        if self.current_menu:
            try:
                self.current_menu.close()
            except Exception:
                pass
            self.current_menu = None
        self.current_menu = MenuWindow(self, items, pos[0], pos[1])

    def on_menu_closed(self, win) -> None:
        if self.current_menu is win:
            self.current_menu = None

    def _fence_menu_items(self, win: FenceWindow) -> list:
        """格子右键菜单（根层）。配色/透明度走"下钻"，不再靠连点循环。"""
        f = win.fence
        pname = theme.preset(f.preset)["name"]
        oname = theme.opacity_name(float(self.state.options.get("card_alpha", 0.75)))
        return [
            self._mi(f"配色：{pname}", submenu=self._preset_menu(win)),
            self._mi(f"透明度：{oname}", submenu=self._opacity_menu(win)),
            self._sep(),
            self._mi(self._paste_label(), lambda: self.paste_into(win),
                     enabled=self.clipboard_count() > 0),
            self._mi("新建格子", self.new_fence),
            self._mi("展开格子" if f.collapsed else "折叠格子", win.toggle_fold),
            self._mi("重命名…", lambda: self.rename_fence(win)),
            self._sep(),
            self._mi("按规则整理此格", lambda: self.organize_fence(win)),
            self._mi("在此新建文件夹", lambda: self.new_folder_in(win)),
            self._mi("全部格子整齐排布", self.arrange_fences),
            self._mi("刷新", lambda: (self.sync_state(), self.refresh_all())),
            self._sep(),
            self._mi("自动整理新文件：" + ("开" if self.state.options.get("auto_classify", True) else "关"),
                     self.toggle_auto_classify),
            self._mi("开机自启：" + ("开" if W.autostart_enabled() else "关"), self.toggle_autostart),
            self._mi("隐藏系统桌面图标：" + ("开" if self._icons_hidden else "关"),
                     self.toggle_system_icons),
            self._sep(),
            self._mi("隐藏所有格子", self.hide_all),
            self._mi("退出桌格", self.quit),
            self._sep(),
            self._mi("删除此格子（不动文件）", lambda: self.delete_fence(win), danger=True),
        ]

    def _paste_label(self) -> str:
        n = self.clipboard_count()
        return f"粘贴到此格（{n} 项）" if n > 1 else "粘贴到此格"

    def _preset_menu(self, win: FenceWindow) -> list:
        cur = win.fence.preset
        items = [self._mi("配色", header=True)]
        for key in theme.PRESET_KEYS:
            p = theme.preset(key)
            items.append(self._mi(
                p["name"], (lambda k=key: self.set_preset(win, k)),
                swatch=p["accent"], checked=(key == cur)))
        items.append(self._sep())
        items.append(self._mi("‹ 返回", submenu=lambda: self._fence_menu_items(win)))
        return items

    def _opacity_menu(self, win: FenceWindow) -> list:
        cur = float(self.state.options.get("card_alpha", 0.75))
        items = [self._mi("透明度", header=True)]
        for name, alpha in theme.OPACITY_LEVELS:
            items.append(self._mi(
                name, (lambda a=alpha: self.set_opacity(a)),
                checked=abs(cur - alpha) < 0.01))
        items.append(self._sep())
        items.append(self._mi("‹ 返回", submenu=lambda: self._fence_menu_items(win)))
        return items

    def show_fence_menu(self, win: FenceWindow, pos: tuple[int, int]) -> None:
        self.show_menu(self._fence_menu_items(win), pos)

    def show_item_menu(self, win: FenceWindow, indices: list[int], pos: tuple[int, int]) -> None:
        paths = [win.items[i].path for i in indices if 0 <= i < len(win.items)]
        if not paths:
            return
        n = len(paths)
        multi = n > 1
        first = paths[0]
        name = os.path.basename(first)
        items = [
            self._mi(f"打开{'这 ' + str(n) + ' 项' if multi else ''}", lambda: self.open_many(paths)),
            self._mi(f"复制{'这 ' + str(n) + ' 项' if multi else ''}", lambda: self.copy_items(paths)),
            self._mi("打开所在位置", lambda: [W.shell_select(p) for p in paths if os.path.exists(p)]),
            self._sep(),
            self._mi("重命名…", lambda: self.rename_item(first), enabled=not multi),
            self._mi("属性", lambda: W.shell_properties(first) if os.path.exists(first) else None,
                     enabled=not multi),
            self._sep(),
            self._mi("从格子移除", lambda: self.remove_from_fence(win, paths)),
            self._mi("删除到回收站", lambda: self.recycle_items(win, paths), danger=True),
        ]
        self.show_menu(items, pos)

    # ------------------------------------------------------------ 格子操作
    def new_fence(self) -> None:
        default = f"新格子 {len(self.state.fences) + 1}"
        title = dialogs.ask_text(self.root, "新建格子", "给这个格子起个名字：", default)
        if not title:
            return
        mx, my = W.get_cursor_pos()
        left, top, right, bottom = W.work_area()
        x = max(left, min(mx - 40, right - 340))
        y = max(top, min(my - 20, bottom - 380))
        f = self.state.new_fence(title, x, y, 336, 348,
                                 preset=theme.PRESET_KEYS[len(self.state.fences) % 6])
        win = self._create_window(f)
        win.invalidate()
        self.state.save()
        self.toast(f"已新建「{title}」，把文件拖进去吧")

    def rename_fence(self, win: FenceWindow) -> None:
        new = dialogs.ask_text(self.root, "重命名格子", "格子名称：", win.fence.title)
        if not new:
            return
        win.fence.title = new
        win.invalidate()
        self.state.touch()
        self.state.save()

    def cycle_preset(self, win: FenceWindow) -> None:
        keys = theme.PRESET_KEYS
        i = keys.index(win.fence.preset) if win.fence.preset in keys else 0
        self.set_preset(win, keys[(i + 1) % len(keys)])

    def set_preset(self, win: FenceWindow, key: str) -> None:
        win.fence.preset = key
        win.invalidate()
        self.state.touch()
        self.state.save()
        self.toast("配色：" + theme.preset(key)["name"])

    def set_opacity(self, alpha: float) -> None:
        self.state.options["card_alpha"] = alpha
        self.state.touch()
        self.state.save()
        for w in self.windows.values():
            w.invalidate()
        self.toast("透明度：" + theme.opacity_name(alpha))

    def cycle_opacity(self) -> None:
        """在 不透明 / 半透明 / 通透 之间轮换。"""
        levels = theme.OPACITY_LEVELS
        cur = float(self.state.options.get("card_alpha", 0.82))
        idx = min(range(len(levels)), key=lambda i: abs(levels[i][1] - cur))
        name, alpha = levels[(idx + 1) % len(levels)]
        self.state.options["card_alpha"] = alpha
        self.state.touch()
        self.state.save()
        for win in self.windows.values():
            win.invalidate()
        self._refresh_tray_menu()
        self.toast("透明度：" + name)

    def organize_fence(self, win: FenceWindow) -> None:
        f = win.fence
        rule = f.rule
        if rule in ("none", ""):
            opts = [(k, RULES[k]) for k in RULE_KEYS if k not in ("none",)]
            rule = dialogs.choose(self.root, "按规则整理", "这个格子要收纳哪些文件？", opts,
                                  "docs" if f.title in ("", "中转站") else rule) or None
            if not rule:
                return
            f.rule = rule
        entries = scan.scan()
        matched = [e.path for e in entries if match_rule(rule, e.path)]
        for p in matched:
            other = self.state.fence_of(p)
            if other and other is not f:
                other.items.remove(p)
            if p not in f.items:
                f.items.insert(0, p)
        self.state.ignored -= set(matched)
        self.state.touch()
        self.state.save()
        self.refresh_all()
        self.toast(f"已按「{RULES.get(rule, rule)}」整理 {len(matched)} 项")

    def new_folder_in(self, win: FenceWindow) -> None:
        name = dialogs.ask_text(self.root, "新建文件夹", "文件夹名称：", "新建文件夹")
        if not name:
            return
        base = scan.primary_desktop()
        if not base:
            self.toast("找不到桌面目录")
            return
        target = os.path.join(base, name)
        i = 2
        while os.path.exists(target):
            target = os.path.join(base, f"{name} ({i})")
            i += 1
        try:
            os.makedirs(target)
        except OSError as e:
            self.toast(f"创建失败：{e.strerror or e}")
            return
        self.attach_paths(win.fence, [target])

    def delete_fence(self, win: FenceWindow) -> None:
        if not dialogs.confirm(self.root, "删除格子",
                               f"删除格子「{win.fence.title}」？\n桌面上的文件不会被删除。",
                               "删除", danger=True):
            return
        fid = win.fence.id
        try:
            win.destroy()
        except Exception:
            pass
        self.windows.pop(fid, None)
        self.state.delete_fence(fid)
        self.state.save()
        self._refresh_tray_menu()

    def toggle_hidden(self) -> None:
        if self._hidden:
            self.show_all()
        else:
            self.hide_all()

    def hide_all(self) -> None:
        self._hidden = True
        self.state.options["hidden"] = True
        self.state.touch()
        self.state.save()
        for win in self.windows.values():
            win.hide()
        self._refresh_tray_menu()
        self.toast("格子已隐藏，托盘图标可再打开")

    def show_all(self) -> None:
        self._hidden = False
        self.state.options["hidden"] = False
        self.state.touch()
        self.state.save()
        for win in self.windows.values():
            win.show()
            win.invalidate()
        self._refresh_tray_menu()

    def toggle_system_icons(self) -> None:
        self._apply_takeover(not self._icons_hidden)

    def peek(self) -> None:
        """第二次点快捷方式：把格子临时提到最前，提示"我已经在跑了"。

        用户看到的"打不开"通常是：程序早就在跑，但格子是桌面层，被浏览器等窗口盖住了。
        冒头的这两秒把卡片切成不透明——半透明的卡片浮在别的窗口上会透出底层内容，
        看着像没渲染好。
        """
        if self._hidden:
            self.show_all()
        self.toast("桌格已经在运行")
        self._peek_opaque = True
        for win in self.windows.values():
            win.set_topmost(True)
            win.invalidate()
        self._peek_timer = getattr(self, "_peek_timer", 0) + 1
        token = self._peek_timer
        self.root.after(2400, lambda: self._unpeek(token))

    def _unpeek(self, token: int) -> None:
        if token != getattr(self, "_peek_timer", 0):
            return
        self._peek_opaque = False
        for win in self.windows.values():
            win.set_topmost(bool(self.dev_topmost))
            win.invalidate()

    def _apply_takeover(self, on: bool, quiet: bool = False) -> bool:
        """on=True：隐藏系统桌面图标（但保留 DefView），桌面只留格子。

        早期版本是直接隐藏 SHELLDLL_DefView，副作用是桌面右键菜单一起消失；
        现在改用 shell 自己的「显示桌面图标」命令，DefView 一直在，
        桌面右键、往桌面拖文件都正常。退出时按「启动前的状态」还原。

        返回是否成功。开机自启时这个方法可能比资源管理器起得早，
        那时 DefView 还没建好，调用会失败——调用方会重试。
        """
        if on == self._icons_hidden:
            return True
        if on:
            self._icons_were_visible = W.desktop_icons_visible()
        ok = W.set_desktop_icons_visible(not on)
        if not ok:
            if not quiet:
                self.toast("无法控制系统桌面图标")
            return False
        self._icons_hidden = on
        self.state.options["hide_desktop_icons"] = on
        self.state.touch()
        self.state.save()
        self._refresh_tray_menu()
        if not quiet:
            self.toast("已接管桌面图标，只显示格子" if on else "已恢复系统桌面图标")
        return True

    def _retry_takeover(self, left: int) -> None:
        """开机时 DefView 可能还没就绪，隔一会儿再试，最多试十几次。"""
        if self._quitting or left <= 0:
            return
        W.ensure_defview_visible()
        if self._apply_takeover(bool(self.state.options.get("hide_desktop_icons", True)),
                                quiet=True):
            return
        self.root.after(1500, lambda: self._retry_takeover(left - 1))

    # ------------------------------------------------------------ 项目操作
    def open_item(self, path: str) -> None:
        if not os.path.exists(path):
            self.toast("文件已不存在")
            self.sync_state()
            self.refresh_all()
            return
        # 快捷方式指向的程序已经在跑时，直接把它切到前台。
        # 很多单实例软件（托盘类）被再启动一次会直接退出，窗口不弹，
        # 看起来就是"双击没反应"——HiFox、熊猫上网都是这个毛病。
        target = W.resolve_shortcut(path) if path.lower().endswith(".lnk") else ""
        own = os.path.abspath(sys.executable).lower()
        is_self = target.lower() in (own, "桌格.exe", "deskfence.exe") or \
            os.path.basename(target).lower() in ("桌格.exe", "deskfence.exe")
        if target.lower().endswith((".exe", ".com")) and not is_self:
            name = os.path.basename(target)
            pids = W.processes_of(name)
            wins = W.windows_of(pids) if pids else []
            # 目标是我们自己的格子（比如桌面上的「桌格」快捷方式）→ 交给单实例唤醒逻辑
            if wins and W.window_class(wins[0]) == "DeskFenceLayer":
                wins = []
            if pids:
                if wins and W.activate_window(wins[0]):
                    self.toast(f"「{os.path.splitext(name)[0]}」已在运行，已切到前台")
                    return
                if not wins:
                    self.toast(f"「{os.path.splitext(name)[0]}」已在后台运行，可从托盘图标打开")
                    return
        if not W.shell_open(path):
            self.toast("打开失败")

    def open_many(self, paths: list[str]) -> None:
        for p in paths[:12]:
            self.open_item(p)

    # ------------------------------------------------------------ 复制 / 粘贴
    def copy_items(self, paths: list[str]) -> None:
        """把条目放进系统剪贴板：之后能在资源管理器（或别的程序）里 Ctrl+V。"""
        files = [p for p in paths if os.path.exists(p)]
        if not files:
            self.toast("文件已不存在")
            return
        if W.set_clipboard_files(files):
            self.toast(f"已复制 {len(files)} 项，可在资源管理器里粘贴" if len(files) > 1
                       else "已复制，可在资源管理器里粘贴")
        else:
            self.toast("复制失败")

    def clipboard_count(self) -> int:
        try:
            return len(W.clipboard_files())
        except Exception:
            return 0

    def _copy_one(self, src: str, dest_dir: str) -> str:
        base = os.path.basename(src.rstrip("\\/")) or "新文件"
        stem, ext = os.path.splitext(base)
        target = os.path.join(dest_dir, base)
        n = 1
        while os.path.exists(target):
            suffix = " - 副本" if n == 1 else f" - 副本 ({n})"
            target = os.path.join(dest_dir, f"{stem}{suffix}{ext}")
            n += 1
        if os.path.isdir(src):
            shutil.copytree(src, target)
        else:
            shutil.copy2(src, target)
        return target

    def paste_into(self, win: FenceWindow) -> None:
        """把剪贴板里的文件复制到桌面，并归到当前格子（同名自动加" - 副本"）。"""
        files = W.clipboard_files()
        if not files:
            self.toast("剪贴板里没有文件")
            return
        dest = scan.primary_desktop()
        if not dest:
            self.toast("找不到桌面目录")
            return
        made: list[str] = []
        for p in files:
            if not os.path.exists(p):
                continue
            try:
                made.append(self._copy_one(p, dest))
            except Exception:
                traceback.print_exc()
        if not made:
            self.toast("粘贴失败")
            return
        f = win.fence
        for p in reversed(made):
            if p not in f.items:
                f.items.insert(0, p)
        self.state.touch()
        self.state.save()
        win.reload_items()
        win.invalidate()
        self.toast(f"已粘贴 {len(made)} 项到「{f.title}」" if len(made) > 1
                   else f"已粘贴「{os.path.basename(made[0])}」")

    def rename_item(self, path: str) -> None:
        if not os.path.exists(path):
            self.toast("文件已不存在")
            return
        base = os.path.basename(path)
        new = dialogs.ask_text(self.root, "重命名", "新名称：", base)
        if not new or new == base:
            return
        target = os.path.join(os.path.dirname(path), new)
        if os.path.exists(target):
            self.toast("同名文件已存在")
            return
        try:
            os.rename(path, target)
        except OSError as e:
            self.toast(f"重命名失败：{e.strerror or e}")
            return
        for f in self.state.fences:
            f.items[:] = [target if p == path else p for p in f.items]
        self.state.ignored.discard(path)
        self.state.touch()
        self.state.save()
        self.refresh_all()

    def attach_paths(self, fence: Fence, paths: list[str]) -> None:
        added = 0
        for p in paths:
            if not os.path.exists(p):
                continue
            for f in self.state.fences:
                if p in f.items and f is not fence:
                    f.items.remove(p)
            self.state.ignored.discard(p)
            if p not in fence.items:
                fence.items.insert(0, p)
                added += 1
        if added:
            self.state.touch()
            self.state.save()
            win = self.windows.get(fence.id)
            if win:
                win.reload_items()
                win.invalidate()
            self.toast(f"已加入「{fence.title}」：{added} 项")

    def move_items_to(self, paths: list[str], target: Fence, index: int = -1) -> None:
        self.state.move_items(paths, target, index)
        self.state.save()
        self.refresh_all()
        self.toast(f"已移动到「{target.title}」")

    def detach_items(self, paths: list[str]) -> None:
        """把文件从格子拖到空白处：收进「中转站」，保证桌面上还看得见它。"""
        inbox = self._inbox()
        if inbox is not None:
            if all(p in inbox.items for p in paths):
                # 本来就在中转站里：拖到空白处等于原地不动，给个提示而不是毫无反应
                self.toast("已在中转站，拖到其它格子可以移动")
                return
            self.state.move_items(paths, inbox)
            self.state.save()
            self.refresh_all()
            self.toast(f"已移到「{inbox.title}」")
            return
        self.state.move_items(paths, None)
        self.state.save()
        self.refresh_all()

    def remove_from_fence(self, win: FenceWindow, paths: list[str]) -> None:
        """从格子移除 = 挪到「中转站」，而不是彻底不管。

        桌面图标被接管后，"不管"就意味着从桌面上消失，用户会以为文件丢了。
        """
        inbox = self._inbox(exclude=win.fence)
        if inbox is not None:
            self.state.move_items(paths, inbox)
            self.state.save()
            self.refresh_all()
            self.toast(f"已移到「{inbox.title}」")
            return
        for p in paths:
            if p in win.fence.items:
                win.fence.items.remove(p)
            self.state.ignored.add(p)
        self.state.touch()
        self.state.save()
        win.reload_items()
        win.invalidate()
        self.toast("已从格子移除")

    def recycle_items(self, win: FenceWindow, paths: list[str]) -> None:
        n = len(paths)
        label = f"这 {n} 个项目" if n > 1 else os.path.basename(paths[0])
        if not dialogs.confirm(self.root, "删除到回收站",
                               f"把 {label} 删除到回收站？\n（可在回收站里还原）", "删除",
                               danger=True):
            return
        W.recycle([p for p in paths if os.path.exists(p)])
        for p in paths:
            for f in self.state.fences:
                if p in f.items:
                    f.items.remove(p)
            self.state.ignored.discard(p)
        self.state.touch()
        self.state.save()
        self.refresh_all()

    # ------------------------------------------------------------ 退出
    def quit(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        try:
            self.state.save(force=True)
        except Exception:
            pass
        try:
            if self._icons_hidden:
                # 还原到「我们启动前」的状态，别替别的软件做决定
                W.set_desktop_icons_visible(self._icons_were_visible)
        except Exception:
            pass
        for win in list(self.windows.values()):
            try:
                win.destroy()
            except Exception:
                pass
        self.windows.clear()
        try:
            self.tray.stop()
        except Exception:
            pass
        try:
            self.root.quit()
            self.root.destroy()
        except Exception:
            pass

    def run(self) -> None:
        self.root.mainloop()
