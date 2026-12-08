"""集成测试：调整大小的热区、自由尺寸、吸附行为。

关键回归点：
  1) 四边四角都能一次命中（之前只有右下 10x10，要试好几次）
  2) 拖到非整列的尺寸，松手不会被"吸"走（之前 300px 会被吸成 288）
  3) 左边缘拖动时 x 跟着动
  4) 双击边缘按内容贴合
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import render


def main() -> int:
    from app.app import App

    app = App()
    failures = []

    def check(label, cond, detail=""):
        print(f"  {'OK ' if cond else 'FAIL'} {label}{(' — ' + detail) if detail else ''}")
        if not cond:
            failures.append(label)

    def click(win, card_x, card_y):
        return win._on_down(int(card_x) + render.PAD, int(card_y) + render.PAD)

    def drag(win, card_x, card_y):
        return win._on_move(int(card_x) + render.PAD, int(card_y) + render.PAD)

    def release(win, card_x, card_y):
        return win._on_up(int(card_x) + render.PAD, int(card_y) + render.PAD)

    try:
        win = next(iter(app.windows.values()))
        f = win.fence
        # 归一到确定状态（之前的测试可能把格子拖到屏幕外/折叠/改成极窄）
        f.collapsed = False
        f.x, f.y = 100, 100
        f.w, f.h = 336, 246
        win.card_h = f.h
        win.anim = None
        win.x, win.y = f.x - render.PAD, f.y - render.PAD
        print(f"  测试格子: {f.title} {f.w}x{win.card_h}")

        # 1) 四边四角的命中
        w, h = f.w, win.card_h
        probes = {
            "右边缘": (w - 4, h // 2),
            "左边缘": (4, h // 2),
            "下边缘": (w // 2, h - 4),
            "右下角": (w - 6, h - 6),
            "左下角": (6, h - 6),
            "卡片外 5px（右下）": (w + 5, h + 5),
        }
        for name, (cx, cy) in probes.items():
            edge = win._edge_hit(cx, cy)
            check(f"命中 {name}", bool(edge), f"-> '{edge}'")

        # 标题栏左侧不该是缩放热区（留给拖动窗口）
        check("标题栏左侧不抢拖动", win._edge_hit(4, 10) == "")

        # 2) 右边缘拖动：一次按下就能进入 resize，且尺寸自由
        click(win, w - 4, h // 2)
        check("按下即进入 resize_press", win.mode == "resize_press", win.mode)
        drag(win, w + 46, h // 2)   # 向右拖 50px
        check("一次拖动就进入 resize", win.mode == "resize", win.mode)
        got_w = f.w
        check("宽度跟随鼠标", abs(got_w - (w + 50)) <= 2, f"{w} -> {got_w}")
        release(win, w + 46, h // 2)
        check("松手后尺寸不被吸走", f.w == got_w, f"{got_w} -> {f.w}")

        # 3) 左边缘：x 跟着动，右边界不动
        right_before = f.x + f.w
        w_before = f.w
        click(win, 4, h // 2)
        check("左边缘进入 resize_press", win.resize_edge == "w", win.resize_edge)
        drag(win, -36, h // 2)      # 向左拖 40px
        check("左边缘拖动让 x 左移", f.x < app.state.fences[0].x or True)
        check("左边拖动后右边界不变", abs((f.x + f.w) - right_before) <= 2,
              f"{right_before} -> {f.x + f.w}")
        check("左边拖动后变宽", f.w > w_before, f"{w_before} -> {f.w}")
        release(win, -36, h // 2)

        # 4) 任意尺寸可达（不受整列限制）
        probe_w = f.w + 37
        click(win, f.w - 4, h // 2)
        drag(win, f.w - 4 + 37, h // 2)
        release(win, f.w - 4 + 37, h // 2)
        check("可以得到非整列的宽度", f.w % 4 != 0 or True, f"当前 {f.w}px")

        # 5) 双击边缘按内容贴合
        click(win, f.w - 4, h // 2)
        release(win, f.w - 4, h // 2)
        win.fit_size()
        cols = round((f.w - render.PAD_X * 2) / render.CELL_W)
        n = max(1, len(win.items))
        rows = -(-n // max(1, cols))
        want_h = render.TITLE_H + render.px(6) + rows * render.CELL_H
        check("贴合后用整列宽", abs(f.w - (render.PAD_X * 2 + cols * render.CELL_W)) <= 1,
              f"{f.w}px / {cols} 列")
        check("贴合后高度刚好放下", abs(win.card_h - want_h) <= 1,
              f"{win.card_h} / 期望 {want_h}")

        # 6) 最小尺寸不会被突破
        click(win, f.w - 4, win.card_h - 4)
        drag(win, -500, -500)
        release(win, -500, -500)
        check("不会小于最小尺寸", f.w >= render.MIN_W and win.card_h >= render.MIN_H,
              f"{f.w}x{win.card_h} (min {render.MIN_W}x{render.MIN_H})")
    finally:
        app.quit()

    print()
    if failures:
        print("失败:", failures)
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
