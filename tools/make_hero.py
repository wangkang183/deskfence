"""生成一张效果预览图（用真实图标 + 真实渲染器，背景为模拟桌面）。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageDraw

from app import icons, model, render, scan, theme, winapi as W

W.co_init()

DESK = scan.primary_desktop() or os.path.join(os.environ["USERPROFILE"], "Desktop")
entries = scan.scan()


def items_for(rule: str, limit: int = 12):
    out = []
    for e in entries:
        if model.match_rule(rule, e.path):
            out.append(render.Item(path=e.path, name=(e.name if e.is_dir else os.path.splitext(e.name)[0]),
                                   icon=icons.get_icon(e.path, render.ICON), is_dir=e.is_dir))
        if len(out) >= limit:
            break
    return out


FENCES = [
    ("我的文件夹", "folders", "slate"),
    ("文档", "docs", "ocean"),
    ("快捷方式", "shortcuts", "violet"),
    ("中转站", "none", "amber"),
]

W2, H2 = 1600, 900
# 模拟桌面背景：深青绿渐变 + 一点点暗角
bg = Image.new("RGBA", (W2, H2))
d = ImageDraw.Draw(bg)
for y in range(H2):
    t = y / H2
    d.line([(0, y), (W2, y)], fill=theme.mix((23, 104, 112), (12, 62, 68), t) + (255,))
vign = Image.new("L", (W2, H2), 0)
ImageDraw.Draw(vign).ellipse([-W2 * 0.2, -H2 * 0.5, W2 * 1.2, H2 * 1.5], fill=60)
bg = Image.composite(Image.new("RGBA", (W2, H2), (0, 0, 0, 255)), bg,
                     vign.point(lambda v: int(v * 0.35)))

# 布局：底部对齐一行
gap = 26
x = 96
cards = []
for title, rule, preset in FENCES:
    it = items_for(rule, 9)
    cols = max(1, (336 - render.PAD_X * 2) // render.CELL_W)
    rows = max(1, -(-len(it) // cols))
    h = render.TITLE_H + render.px(6) + rows * render.CELL_H + render.px(8)
    v = render.CardView(w=336, h=h, preset=preset, title=title, items=it,
                        hover=2 if preset == "ocean" else -1, selected={5} if preset == "violet" else set())
    cards.append(render.render_card(v))
    x += 336 + gap

base_y = H2 - 40
for i, (title, rule, preset) in enumerate(FENCES):
    pass

x = 96
for (title, rule, preset), img in zip(FENCES, cards):
    y = base_y - img.height
    bg.alpha_composite(img, (x - render.PAD, y - render.PAD))
    x += 336 + gap

# 右上角放一个提示条示例
toast = render.render_toast("已加入「文档」：3 项")
bg.alpha_composite(toast, (40, 60))

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "preview", "hero.png")
os.makedirs(os.path.dirname(out), exist_ok=True)
bg.convert("RGB").save(out)
print("saved", out, bg.size)
