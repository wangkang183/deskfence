"""把"条目右键菜单"和"格子菜单"渲染成图，检查复制/粘贴项的位置和文案。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image

from app import render


def main() -> int:
    from app.app import App

    app = App()
    try:
        win = next(iter(app.windows.values()))
        root = app._fence_menu_items(win)
        # 条目菜单（和 show_item_menu 里一致）
        paths = win.fence.items[:1] or [os.path.join(os.environ["USERPROFILE"], "Desktop")]
        n = len(paths)
        item_items = [
            app._mi("打开", lambda: None),
            app._mi(f"复制{'这 ' + str(n) + ' 项' if n > 1 else ''}", lambda: None),
            app._mi("打开所在位置", lambda: None),
            app._sep(),
            app._mi("重命名…", lambda: None),
            app._mi("属性", lambda: None),
            app._sep(),
            app._mi("从格子移除", lambda: None),
            app._mi("删除到回收站", lambda: None, danger=True),
        ]
        outs = []
        for items in (item_items, root[:8]):
            w, h = render.menu_layout(items)
            img, _ = render.render_menu(items, w)
            outs.append(img)
        sheet = Image.new("RGBA", (sum(i.width for i in outs) + 30,
                                   max(i.height for i in outs) + 20), (20, 90, 96, 255))
        x = 10
        for img in outs:
            sheet.alpha_composite(img, (x, 10))
            x += img.width + 10
        out = os.path.join("tools", "preview", "menu_copy.png")
        sheet.save(out)
        print("saved", out, sheet.size)
    finally:
        app.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
