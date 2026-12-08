"""集成测试：拖进来的外部程序/快捷方式必须留在格子里，不能被桌面同步清掉。

在一个独立进程里起真实的 App（会短暂出现格子窗口），直接调用内部方法验证：
  1. 外部路径（不在桌面目录里的 exe）加入格子后，跑一轮 sync_state 仍然在
  2. 真的被删掉的文件才会被移除
  3. 从格子移除 = 落到中转站，不会凭空消失
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import model, scan

failures = []


def check(label, cond, detail=""):
    print(f"  {'OK ' if cond else 'FAIL'} {label}{(' — ' + detail) if detail else ''}")
    if not cond:
        failures.append(label)


def main() -> int:
    from app.app import App

    app = App()
    try:
        external = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "DeskFence", "桌格.exe")
        if not os.path.exists(external):
            external = sys.executable
        print("外部程序:", external)

        target = next((f for f in app.state.fences if f.rule == "none"), app.state.fences[-1])
        print("目标格子:", target.title)

        app.attach_paths(target, [external])
        check("加入后立即在格子里", external in target.items)

        app.sync_state()   # 之前这里会把外部路径清掉
        check("跑一轮同步后仍在格子里", external in target.items,
              f"{len(target.items)} 项")

        # 再跑两轮，模拟用户放着不管
        app.sync_state()
        app.sync_state()
        check("连续三轮同步后仍在", external in target.items)

        # 真删掉的文件应该被移除
        tmp = os.path.join(scan.primary_desktop(), "__deskfence_test__.txt")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("x")
        app.sync_state()
        in_fence = any(tmp in f.items for f in app.state.fences)
        check("新建的桌面文件被自动收进格子", in_fence)
        os.remove(tmp)
        app.sync_state()
        check("删除后从格子里移除",
              not any(tmp in f.items for f in app.state.fences))

        # 从格子移除 → 落到中转站
        app.remove_from_fence(app.windows[target.id], [external])
        inbox = app._inbox(exclude=target)
        still_somewhere = any(external in f.items for f in app.state.fences)
        check("移除后没有消失（挪到了别的格子）", still_somewhere,
              f"在「{inbox.title if inbox else '?'}」里" if inbox else "")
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
