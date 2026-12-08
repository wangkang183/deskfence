"""集成测试：单击条目不再留"选中高亮"，右键也不再偷偷选中。"""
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

    try:
        win = next(iter(app.windows.values()))
        f = win.fence
        f.collapsed = False
        f.x, f.y = 100, 100
        f.w, f.h = 336, 246
        win.card_h = f.h
        win.anim = None
        win.x, win.y = f.x - render.PAD, f.y - render.PAD
        win.reload_items()
        win.paint()

        view = win.view
        if not win.items:
            print("该格子没有条目，跳过")
            return 0

        # 第一条的格子坐标
        cx = view.grid_x + render.CELL_W // 2
        cy = view.grid_y + render.CELL_H // 2
        pad = render.PAD
        win._on_down(pad + cx, pad + cy)
        check("按下时进入 item_press（有按下反馈）", win.mode == "item_press", win.mode)
        check("按下不再设置选中态", win.selected == set(), str(win.selected))
        win._on_up(pad + cx, pad + cy)
        check("松手后没有残留选中高亮", win.selected == set(), str(win.selected))
        check("松手后按下态被清掉", win.pressed_item == -1, str(win.pressed_item))

        # 右键不应改变选中态
        win.selected = set()
        win._on_right(pad + cx, pad + cy)
        check("右键不偷偷选中", win.selected == set(), str(win.selected))
        try:
            app.current_menu.close()
        except Exception:
            pass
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
