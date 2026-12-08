"""集成测试：跨格子拖拽（回归"中转站里的文件拖不出来"）。

之前的 bug：拖拽取的是"选中项"，而单击不再选中，导致拖拽路径永远为空、直接 return。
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

    def place(win, x, y, w=336, h=246):
        f = win.fence
        f.collapsed = False
        f.x, f.y, f.w, f.h = x, y, w, h
        win.card_h = h
        win.anim = None
        win.x, win.y = f.x - render.PAD, f.y - render.PAD
        win.reload_items()
        win.paint()

    def cell_center(win, idx):
        v = win.view
        cols = max(1, v.cols)
        return (v.grid_x + (idx % cols) * render.CELL_W + render.CELL_W // 2,
                v.grid_y + (idx // cols) * render.CELL_H + render.CELL_H // 2)

    def drag(win, idx, to_screen):
        """按下第 idx 个图标，拖到屏幕坐标 to_screen 松手。"""
        cx, cy = cell_center(win, idx)
        pad = render.PAD
        if render.cell_at(win.view, cx, cy) != idx:
            return f"抓取点没落在第 {idx} 个格子上（cell_at={render.cell_at(win.view, cx, cy)}）"
        win._on_down(pad + cx, pad + cy)
        if win.mode != "item_press":
            return f"按下后 mode={win.mode}"
        dx = to_screen[0] - (win.x + pad + cx)
        dy = to_screen[1] - (win.y + pad + cy)
        win._on_move(pad + cx + max(20, dx // 3), pad + cy + max(20, dy // 3))
        if win.mode != "drag":
            return f"移动后 mode={win.mode}"
        win._on_move(pad + cx + dx, pad + cy + dy)
        win._on_up(pad + cx + dx, pad + cy + dy)
        return ""

    try:
        wins = list(app.windows.values())
        src = next((w for w in wins if w.fence.items), None)
        if src is None:
            print("没有任何条目，跳过")
            return 0
        dst = next(w for w in wins if w is not src)
        src_path = src.fence.items[0]
        print(f"  源: {src.fence.title} / 目标: {dst.fence.title} / 拖拽: {os.path.basename(src_path)}")

        # 1) 拖到另一个格子
        place(src, 100, 100)
        place(dst, 600, 100)
        err = drag(src, 0, (dst.fence.x + dst.fence.w // 2, dst.fence.y + 120))
        check("拖拽过程正常", not err, err)
        check("条目落到目标格子", src_path in dst.fence.items, dst.fence.title)
        check("源格子已移除", src_path not in src.fence.items, src.fence.title)

        # 2) 再拖回去
        place(src, 100, 100)
        place(dst, 600, 100)
        if src_path in dst.fence.items:
            idx = dst.fence.items.index(src_path)
            if idx >= len(dst.view.items):
                dst.reload_items()
                dst.paint()
            err = drag(dst, idx, (src.fence.x + src.fence.w // 2, src.fence.y + 120))
            check("回拖过程正常", not err, err)
            check("能拖回原来的格子", src_path in src.fence.items, src.fence.title)
        else:
            check("回拖前置条件", False, "条目不在目标格子里")

        # 3) 中转站里拖到空白处：给提示而不是毫无反应
        inbox = app._inbox()
        inbox_win = app.windows.get(inbox.id)
        app.move_items_to([src_path], inbox, 0)
        place(inbox_win, 100, 100)
        place(dst, 600, 100)
        notes = []
        orig_toast = app.toast
        app.toast = lambda text: (notes.append(text), orig_toast(text))
        try:
            j = inbox.items.index(src_path)
            err = drag(inbox_win, j, (dst.fence.x, dst.fence.y - 200))   # 空白处
        finally:
            app.toast = orig_toast
        check("空白处松手有提示", any("中转站" in n for n in notes), str(notes))
        check("条目没丢", src_path in inbox.items or src_path in dst.fence.items)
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
