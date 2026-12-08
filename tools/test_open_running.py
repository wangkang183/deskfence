"""验证：双击"已经在跑的"程序时，是把窗口切到前台，而不是徒劳地再启动一次。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import winapi as W


def main() -> int:
    from app.app import App

    app = App()
    failures = []
    notes = []
    orig_toast = app.toast
    app.toast = lambda text: (notes.append(text), orig_toast(text))

    def check(label, cond, detail=""):
        print(f"  {'OK ' if cond else 'FAIL'} {label}{(' — ' + detail) if detail else ''}")
        if not cond:
            failures.append(label)

    try:
        home = os.environ["USERPROFILE"]
        pub = os.environ["PUBLIC"]

        # 1) 目标已在跑、有窗口（熊猫上网）→ 应该切前台
        panda = os.path.join(pub, "Desktop", "熊猫上网.lnk")
        pids = W.processes_of("熊猫上网.exe")
        if pids and W.windows_of(pids):
            notes.clear()
            app.open_item(panda)
            hwnd = W.windows_of(pids)[0]
            fg = W.user32.GetForegroundWindow()
            check("已在运行的程序被切到前台", bool(notes) and "前台" in notes[-1], str(notes[-1:]))
            check("前台窗口确实是它", fg == hwnd, f"fg={fg} 期望={hwnd}")
        else:
            print("  （熊猫上网没在跑，跳过这项）")

        # 2) 目标在跑但没有窗口（HiFox）→ 提示去托盘，不要再启动
        hifox = os.path.join(home, "Desktop", "HiFox.lnk")
        pids2 = W.processes_of("HiFox.exe")
        if pids2 and not W.windows_of(pids2):
            before = len(pids2)
            notes.clear()
            app.open_item(hifox)
            after = len(W.processes_of("HiFox.exe"))
            check("无窗口时给出托盘提示", any("托盘" in n for n in notes), str(notes[-1:]))
            check("没有再多启动一份", after == before, f"{before} -> {after}")
        else:
            print("  （HiFox 状态不符合，跳过这项）")

        # 3) 自己（桌格）走原路径，不能把格子窗口当前台
        own = os.path.join(home, "Desktop", "桌格.lnk")
        notes.clear()
        app.open_item(own)
        check("点自己的快捷方式不误判前台", not any("前台" in n for n in notes), str(notes[-1:]))
    finally:
        app.toast = orig_toast
        app.quit()

    print()
    if failures:
        print("失败:", failures)
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
