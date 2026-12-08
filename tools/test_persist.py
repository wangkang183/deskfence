"""集成测试：位置持久化。

覆盖用户反馈的场景：
  1) 拖完松手，位置**立刻**写盘（不需要等 0.5s 防抖，关机/强杀也不丢）
  2) 系统关机/注销通知（WM_ENDSESSION）时会再存一次
  3) 启动时的校正不再把"靠下放置"的格子挪走
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import model, render


def disk_state():
    with open(model.STATE_PATH, encoding="utf-8") as f:
        return json.load(f)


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
        # 先摆到一个确定的位置（前面的测试可能把格子挪到屏幕外了）
        f.x, f.y = 300, 120
        win.x, win.y = f.x - render.PAD, f.y - render.PAD
        start = (f.x, f.y)
        # 拖标题栏左侧（避开折叠/更多按钮这两个热区）
        pad = render.PAD
        win._on_down(pad + 24, pad + 12)
        win._on_move(pad + 24 + 137, pad + 12 + 53)
        win._on_up(pad + 24 + 137, pad + 12 + 53)
        moved = (f.x, f.y)
        check("拖动确实改了位置", moved != start, f"{start} -> {moved}")

        saved = {d["title"]: (d["x"], d["y"]) for d in disk_state()["fences"]}
        check("松手后立刻写盘", saved.get(f.title) == moved,
              f"文件里 {saved.get(f.title)} / 内存 {moved}")

        # 关机通知：把内存里的位置改掉，再模拟一次 WM_ENDSESSION 落盘
        f.x, f.y = 88, 99
        app.state.touch()
        win.on_session_end()
        saved2 = {d["title"]: (d["x"], d["y"]) for d in disk_state()["fences"]}
        check("关机通知会落盘", saved2.get(f.title) == (88, 99), str(saved2.get(f.title)))

        # 启动校正：靠下摆放的格子不应该被挪走
        left, top, right, bottom = __import__("app.winapi", fromlist=["x"]).work_area()
        f.x, f.y = left + 100, bottom - 80
        app._clamp_fences()
        check("靠下摆放的格子保持原位", (f.x, f.y) == (left + 100, bottom - 80),
              f"-> ({f.x},{f.y})")

        # 完全跑到屏幕外的格子才拉回来
        f.x, f.y = right + 500, bottom + 500
        app._clamp_fences()
        check("完全出屏的格子被拉回", f.x < right and f.y < bottom, f"-> ({f.x},{f.y})")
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
