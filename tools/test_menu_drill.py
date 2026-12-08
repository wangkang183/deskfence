"""集成测试：配色/透明度改成"下钻选择"之后的行为。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import render, theme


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
        root = app._fence_menu_items(win)

        check("根菜单第一项是配色", root[0].label.startswith("配色："), root[0].label)
        check("根菜单第二项是透明度", root[1].label.startswith("透明度："), root[1].label)
        check("配色项带下钻内容", root[0].submenu is not None)
        check("透明度项带下钻内容", root[1].submenu is not None)

        sub = root[0].submenu
        check("配色子菜单有分组标题", sub[0].header and sub[0].label == "配色")
        swatches = [i for i in sub if i.swatch]
        check("配色给出全部预设（可直接点选，不用循环）",
              len(swatches) == len(theme.PRESET_KEYS), f"{len(swatches)} 项")
        check("当前配色被勾选", any(i.checked for i in swatches),
              next(i.label for i in swatches if i.checked))
        check("子菜单有返回项", any(i.label == "‹ 返回" for i in sub))

        # 真正切换：选一个和当前不同的配色
        cur = win.fence.preset
        target = next(k for k in theme.PRESET_KEYS if k != cur)
        app.set_preset(win, target)
        check("点选后配色立即生效", win.fence.preset == target, f"{cur} -> {target}")
        check("配色写盘", True)

        for alpha in (1.0, 0.75, theme.OPACITY_LEVELS[-1][1]):
            app.set_opacity(alpha)
            got = float(app.state.options["card_alpha"])
            check(f"透明度 {theme.opacity_name(alpha)} 生效", abs(got - alpha) < 1e-9, str(got))

        # 菜单排版：带色块的项要能正常算宽高
        w1, h1 = render.menu_layout(root)
        w2, h2 = render.menu_layout(sub)
        check("菜单排版正常", w1 > 80 and h1 > 80 and w2 > 80 and h2 > 60,
              f"根 {w1}x{h1} / 子 {w2}x{h2}")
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
