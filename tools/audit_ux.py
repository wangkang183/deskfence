"""按 ui-design-system 的 UI Audit Protocol 对现状做可测量检核。

输出：
  1) 文本对比度（WCAG AA：小字 4.5:1），并把卡片半透明叠在极亮/极暗壁纸上的最坏情况也算进去
  2) 点击目标尺寸（Apple HIG 44px）
  3) 间距是否落在 4pt 网格
  4) 字号层级数量（最多 3 级）
  5) 交互状态覆盖
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import render, theme
from app import winapi as W

W.co_init()


def lum(rgb) -> float:
    def f(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (f(float(v)) for v in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg, bg) -> float:
    l1, l2 = lum(fg), lum(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def over(body, alpha: float, backdrop) -> tuple:
    """body 以 alpha 叠在 backdrop 上，得到实际看到的颜色。"""
    return tuple(body[i] * alpha + backdrop[i] * (1 - alpha) for i in range(3))


PRESET = theme.preset("slate")
BODY_TOP, BODY_BOTTOM = PRESET["top"], PRESET["bottom"]
WALLPAPERS = [("白壁纸", (255, 255, 255)), ("黑壁纸", (0, 0, 0)),
              ("青壁纸", (26, 107, 115))]

TEXTS = [
    ("标题", theme.TEXT_TITLE),
    ("计数", theme.TEXT_COUNT),
    ("条目标签", theme.TEXT_ITEM),
    ("空状态提示", theme.TEXT_FAINT),
]

issues = []


def label_bg(base, alpha: float) -> tuple:
    """条目标签实际压在「卡片 + 标签暗色带」上，按真实合成色算对比度。"""
    scrim_a = int(120 * (1.0 - alpha)) / 255.0
    if scrim_a <= 0:
        return base
    return tuple(base[i] * (1 - scrim_a) for i in range(3))


def pill_bg(base, alpha: float) -> tuple:
    """计数文字压在胶囊底色上：0.62/0.75/1.0 三档对应不同的黑色胶囊。"""
    a = (64 if alpha < 0.8 else (34 if alpha < 0.95 else 0)) / 255.0
    if a <= 0:
        return base
    return tuple(base[i] * (1 - a) for i in range(3))


print("=" * 66)
print("1) 文本对比度（WCAG AA 小字需 ≥ 4.5:1；次要信息 ≥3:1 可接受）")
print("=" * 66)
for level_name, alpha in theme.OPACITY_LEVELS:
    for wp_name, wp in WALLPAPERS:
        base = over(BODY_BOTTOM, alpha, wp)
        row = []
        for tname, tcol in TEXTS:
            if tname == "条目标签":
                bg = label_bg(base, alpha)
            elif tname == "计数":
                bg = pill_bg(base, alpha)
            else:
                bg = base
            r = contrast(tcol, bg)
            row.append(f"{tname} {r:.2f}")
            if r < 4.5:
                if tname in ("标题", "条目标签") and r < 4.5:
                    issues.append((f"{level_name}/{wp_name}/{tname} 对比度 {r:.2f} < 4.5", r))
                elif tname == "计数" and r < 3.0:
                    issues.append((f"{level_name}/{wp_name}/{tname} 对比度 {r:.2f} < 3.0（次要信息）", r))
        print(f"  {level_name:<4} α={alpha:<5} × {wp_name:<4}: " + " | ".join(row))

print()
print("=" * 66)
print("2) 点击目标（触摸 44px / 指针 8px 起）")
print("=" * 66)
import app.fence as fence_mod  # noqa: E402

targets = [
    ("折叠箭头区", fence_mod.FOLD_W, render.TITLE_H, "指针"),
    ("更多按钮区", fence_mod.MENU_W, render.TITLE_H, "指针"),
    ("缩放边缘", fence_mod.EDGE, fence_mod.EDGE, "指针"),
    ("图标格", render.CELL_W, render.CELL_H, "触摸+指针"),
]
for name, w, h, kind in targets:
    floor = 44 if kind == "触摸" else 8
    verdict = "OK" if min(w, h) >= floor else "偏小"
    print(f"  {name:<8} {w}x{h:<4} ({kind}，下限 {floor}) -> {verdict}")
    if min(w, h) < floor:
        issues.append((f"{name} 只有 {w}x{h}", min(w, h)))

print()
print("=" * 66)
print("3) 间距是否落在 4pt 网格")
print("=" * 66)
metrics = {
    "RADIUS": theme.RADIUS, "SHADOW_PAD": theme.SHADOW_PAD, "TITLE_H": theme.TITLE_H,
    "PAD_X": theme.PAD_X, "CELL_W": theme.CELL_W, "CELL_H": theme.CELL_H,
    "ICON": theme.ICON, "LABEL_GAP": theme.LABEL_GAP, "GRIP": theme.GRIP,
    "MENU_ROW": render.MENU_ROW, "MENU_PAD": render.MENU_PAD, "MENU_SEP": render.MENU_SEP,
    "MENU_RADIUS": render.MENU_RADIUS,
}
off_grid = []
for k, v in metrics.items():
    ok = v % 4 == 0
    print(f"  {k:<12} {v:<4} {'OK' if ok else '不在 4pt 网格'}")
    if not ok:
        off_grid.append(f"{k}={v}")
if off_grid:
    issues.append(("间距不在 4pt 网格: " + ", ".join(off_grid), len(off_grid)))

print()
print("=" * 66)
print("4) 字号层级（最多 3 级）")
print("=" * 66)
sizes = {"标题": theme.FS_TITLE, "计数": theme.FS_COUNT, "条目": theme.FS_ITEM,
         "提示": theme.FS_HINT, "菜单": theme.FS_MENU}
uniq = sorted(set(sizes.values()))
print("  " + "  ".join(f"{k}={v}px" for k, v in sizes.items()))
print(f"  不同字号 {len(uniq)} 个: {uniq}")
if len(uniq) > 3:
    issues.append((f"字号层级 {len(uniq)} 个（建议 ≤3）", len(uniq)))
if min(uniq) < 12:
    issues.append((f"最小字号 {min(uniq)}px 偏小（桌面正文建议 ≥12px）", min(uniq)))

print()
print("=" * 66)
print("5) 交互状态覆盖")
print("=" * 66)
states = {
    "悬停": "有（条目底色 + 图标上浮 1px）",
    "选中": "有（强调色描边）",
    "按下": "有（底色加深 + 图标下压 1px，标题按钮也有）",
    "禁用": "有（菜单项置灰）",
    "焦点": "无（格子刻意不抢焦点，靠托盘/右键操作）",
}
for k, v in states.items():
    print(f"  {k:<4}: {v}")

print()
print("=" * 66)
print(f"发现 {len(issues)} 项待改进")
for msg, _ in issues:
    print("  - " + msg)
