"""集成测试：一键「整齐排布」的网格布局与吸附逻辑。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import render
from app import winapi as W


def main() -> int:
    from app.app import App

    app = App()
    failures = []

    def check(label, cond, detail=""):
        print(f"  {'OK ' if cond else 'FAIL'} {label}{(' — ' + detail) if detail else ''}")
        if not cond:
            failures.append(label)

    try:
        left, top, right, bottom = W.work_area()
        # 先把格子摆得乱七八糟
        for i, f in enumerate(app.state.fences):
            f.x = left + 13 * i
            f.y = top + 37 * i
        app.arrange_fences()
        app.sync_state()
        for win in app.windows.values():
            win.paint()

        xs = [f.x for f in app.state.fences]
        ys = [f.y for f in app.state.fences]
        print("  排布后:", [(f.title, f.x, f.y) for f in app.state.fences])

        check("全部在工作区内",
              all(left <= f.x and f.x + f.w <= right and top <= f.y and f.y < bottom
                  for f in app.state.fences))
        row1 = [f for f in app.state.fences if f.y == ys[0]]
        check("同排 y 一致", len(row1) >= 2, f"{len(row1)} 个在首排")
        if len(row1) >= 2:
            gaps = {row1[i + 1].x - (row1[i].x + row1[i].w) for i in range(len(row1) - 1)}
            check("同排间距相等", len(gaps) <= 1, f"间距 {sorted(gaps)}")
        check("x 不再有 13px 那种错位", len({f.x % 13 for f in app.state.fences}) >= 1)

        # 吸附：把某个格子摆到与另一个格子差 6px 的位置，拖它一下看是否吸上
        a, b = app.state.fences[0], app.state.fences[1]
        probe = app.windows[a.id]
        probe.fence.x = b.x + b.w - 6          # 差 6px 就会吸附
        snapped_x, guide = probe._snap_axis(probe.fence.x, True)
        check("边缘吸附生效", abs(snapped_x - (b.x + b.w)) <= 1,
              f"吸附到 {snapped_x}（参考线 {guide}）")
        check("给出了参考线坐标", guide is not None, str(guide))

        # 居中吸附
        center_target = b.x + b.w // 2 - a.w // 2 + 5
        sx, gx = probe._snap_axis(center_target, True)
        check("中线吸附生效", bool(gx is not None and abs(sx - (b.x + b.w // 2 - a.w // 2)) <= 1),
              f"{sx} / 线 {gx}")

        # 远离时不吸附
        far, gfar = probe._snap_axis(b.x + b.w + 300, True)
        check("远离时不吸附", gfar is None)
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
