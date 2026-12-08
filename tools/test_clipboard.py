"""复制/粘贴测试：剪贴板读写、同名副本命名、粘贴进格子。

粘贴会真的往桌面写文件，所以测试结束会清理干净。
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import scan
from app import winapi as W


def main() -> int:
    from app.app import App

    app = App()
    failures = []
    made: list[str] = []

    def check(label, cond, detail=""):
        print(f"  {'OK ' if cond else 'FAIL'} {label}{(' — ' + detail) if detail else ''}")
        if not cond:
            failures.append(label)

    try:
        win = next(iter(app.windows.values()))
        f = win.fence
        f.collapsed = False
        win.reload_items()

        # 1) 剪贴板读写（源文件放在 A 目录，副本目标放 B 目录，避免"源和目标同目录"）
        srcdir = tempfile.mkdtemp(prefix="deskfence_clip_src_")
        dstdir = tempfile.mkdtemp(prefix="deskfence_clip_dst_")
        src = os.path.join(srcdir, "deskfence_剪贴板测试.txt")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write("hello")
        check("写剪贴板", W.set_clipboard_files([src]))
        check("读回来一致", W.clipboard_files() == [src], str(W.clipboard_files()))
        check("clipboard_count 正确", app.clipboard_count() == 1)

        # 2) 同名副本命名（直接测 _copy_one，不碰桌面）
        a = app._copy_one(src, dstdir)
        b = app._copy_one(src, dstdir)
        c = app._copy_one(src, dstdir)
        check("第一次同名加副本", os.path.basename(a) == "deskfence_剪贴板测试.txt", os.path.basename(a))
        check("第二次副本编号", os.path.basename(b) == "deskfence_剪贴板测试 - 副本.txt",
              os.path.basename(b))
        check("第三次副本递增", os.path.basename(c) == "deskfence_剪贴板测试 - 副本 (2).txt",
              os.path.basename(c))
        check("副本内容正确", os.path.exists(b) and open(b, encoding="utf-8").read() == "hello")

        # 3) 粘贴进格子（会写到桌面）
        dest = scan.primary_desktop()
        check("找到桌面目录", bool(dest), dest)
        W.set_clipboard_files([src])
        before = set(f.items)
        app.paste_into(win)
        added = [p for p in f.items if p not in before]
        made.extend(added)
        check("粘贴后条目进了这个格子", len(added) >= 1, str([os.path.basename(p) for p in added]))
        check("新条目是排在最前面的", f.items[:len(added)] == added)
        check("文件真的落到桌面", all(os.path.dirname(p).lower() == dest.lower() for p in added))

        # 4) 再粘一次 → 副本
        W.set_clipboard_files([src])
        app.paste_into(win)
        added2 = [p for p in f.items if p not in before and p not in made]
        made.extend(added2)
        check("重复粘贴产生副本", any("副本" in os.path.basename(p) for p in added2),
              str([os.path.basename(p) for p in added2]))
    finally:
        # 清理：删桌面上的测试文件，并从格子里移除
        for p in made:
            try:
                if os.path.exists(p):
                    os.remove(p)
            except Exception:
                pass
            for fence in app.state.fences:
                if p in fence.items:
                    fence.items.remove(p)
        app.state.touch()
        app.state.save()
        try:
            os.remove(os.path.join(tempfile.gettempdir(), "deskfence_clip_placeholder"))
        except Exception:
            pass
        app.quit()

    print()
    if failures:
        print("失败:", failures)
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
