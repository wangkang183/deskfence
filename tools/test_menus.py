"""菜单/透明度逻辑单测：档位轮换、托盘菜单文案。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app as appmod
from app import theme


class FakeTray:
    def __init__(self):
        self.menu = None

    def set_menu(self, spec):
        self.menu = spec


class FakeApp:
    """只带 _refresh_tray_menu / cycle_opacity 需要的属性，不建任何窗口。"""

    def __init__(self, alpha=0.75):
        self.state = type("S", (), {})()
        self.state.options = {"card_alpha": alpha, "auto_classify": True}
        self.state.touch = lambda: None
        self.state.save = lambda **kw: None
        self._hidden = False
        self._icons_hidden = False
        self.windows = {}
        self.tray = FakeTray()
        self.notes = []

    def toast(self, text):
        self.notes.append(text)

    def _refresh_tray_menu(self):
        return appmod.App._refresh_tray_menu(self)

    def cycle_opacity(self):
        return appmod.App.cycle_opacity(self)


failures = []

print("1) 档位轮换：按 theme.OPACITY_LEVELS 的顺序循环")
levels = theme.OPACITY_LEVELS
start = levels[1][1] if len(levels) > 1 else levels[0][1]
f = FakeApp(start)
for i in range(len(levels)):
    want = levels[(1 + i + 1) % len(levels)][1]
    f.cycle_opacity()
    got = f.state.options["card_alpha"]
    ok = abs(got - want) < 1e-9
    print(f"   {'OK ' if ok else 'FAIL'} 得到 {got} 期望 {want}  (toast: {f.notes[-1]})")
    if not ok:
        failures.append(f"cycle->{want}")

print("2) 托盘菜单含透明度项且文案跟随当前档位")
f.state.options["card_alpha"] = 0.75
f._refresh_tray_menu()
labels = [row[1] for row in f.tray.menu if row and row[0] != "-"]
print("   菜单项:", " | ".join(labels))
op_line = [x for x in labels if x.startswith("透明度")]
ok = bool(op_line) and "半透明" in op_line[0]
print(f"   {'OK ' if ok else 'FAIL'} {op_line}")
if not ok:
    failures.append("tray opacity label")

print("3) 档位名称映射")
for alpha, want in ((1.0, "不透明"), (0.75, "半透明"), (0.55, "通透"), (0.9, "不透明"), (0.6, "通透")):
    got = theme.opacity_name(alpha)
    ok = got == want
    print(f"   {'OK ' if ok else 'FAIL'} {alpha} -> {got} (期望 {want})")
    if not ok:
        failures.append(f"name({alpha})")

print()
if failures:
    print("失败:", failures)
    sys.exit(1)
print("全部通过")
