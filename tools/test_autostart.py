"""注册表开机自启的读写测试。

注意：会临时改写真实的 Run 项，测试完**原样恢复**（连没有条目这种情况也恢复）。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import winapi as W


def read_raw() -> str | None:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, W._RUN_KEY) as k:
            val, _ = winreg.QueryValueEx(k, W._APP_NAME)
            return str(val)
    except OSError:
        return None


def main() -> int:
    failures = []

    def check(label, cond, detail=""):
        print(f"  {'OK ' if cond else 'FAIL'} {label}{(' — ' + detail) if detail else ''}")
        if not cond:
            failures.append(label)

    original = read_raw()
    print(f"  原始值: {original!r}")
    try:
        # 写入
        check("开启成功", W.set_autostart(True))
        check("读回来是开启状态", W.autostart_enabled())
        cmd = W.autostart_command()
        check("命令非空", bool(cmd), cmd)
        check("命令带引号（路径含空格/中文也安全）", cmd.startswith('"'), cmd[:40])
        check("命令指向一个真实存在的程序或脚本",
              os.path.exists(cmd.strip('"').split('"')[0]), cmd[:60])

        # 关闭
        check("关闭成功", W.set_autostart(False))
        check("读回来是关闭状态", not W.autostart_enabled())
        check("关闭后命令为空", W.autostart_command() == "")

        # 幂等：重复关闭不报错
        check("重复关闭不报错", W.set_autostart(False))
        # 重复开启不重复写
        W.set_autostart(True)
        first = W.autostart_command()
        W.set_autostart(True)
        check("重复开启不会写坏", W.autostart_command() == first)

        # heal：故意写错，再调一次应该修回来（源码模式下要显式关掉 frozen_only）
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, W._RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, W._APP_NAME, 0, winreg.REG_SZ, '"C:\\nowhere\\old.exe"')
        check("失效路径能被识别", W.autostart_command() != W._startup_command())
        check("heal 修正了它", W.heal_autostart(frozen_only=False))
        check("修正后与当前命令一致", W.autostart_command() == W._startup_command(),
              W.autostart_command())
        check("已经正确时 heal 不做多余写入", not W.heal_autostart(frozen_only=False))
        # 源码模式下默认的 heal 不应该动注册表（否则会把已安装版本的自启项改坏）
        if not getattr(sys, "frozen", False):
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, W._RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, W._APP_NAME, 0, winreg.REG_SZ, '"C:\\installed\\桌格.exe"')
            before = W.autostart_command()
            W.heal_autostart()          # 默认 frozen_only=True
            check("源码运行时不篡改已安装版本的自启项", W.autostart_command() == before,
                  W.autostart_command())
    finally:
        # 还原现场
        if original is None:
            W.set_autostart(False)
        else:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, W._RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, W._APP_NAME, 0, winreg.REG_SZ, original)
        print(f"  已恢复为: {read_raw()!r}")

    print()
    if failures:
        print("失败:", failures)
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
