"""三档透明度对比预览（分别贴在亮/暗两种桌面上看观感）。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageDraw

from app import icons, model, render, scan, theme, winapi as W

W.co_init()

DESK = scan.primary_desktop()
entries = scan.scan()
items = []
for e in entries:
    if e.is_dir or e.name.lower().endswith((".lnk", ".docx", ".html")):
        items.append(render.Item(path=e.path,
                                 name=(e.name if e.is_dir else os.path.splitext(e.name)[0]),
                                 icon=icons.get_icon(e.path, render.ICON), is_dir=e.is_dir))
items = items[:9]

LEVELS = theme.OPACITY_LEVELS
CARD_W, CARD_H = 336, 380
GAP = 24


def bg_image(kind: str, w: int, h: int) -> Image.Image:
    img = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(img)
    if kind == "dark":
        for y in range(h):
            t = y / h
            d.line([(0, y), (w, y)], fill=theme.mix((16, 70, 78), (10, 44, 50), t) + (255,))
    else:
        for y in range(h):
            t = y / h
            d.line([(0, y), (w, y)], fill=theme.mix((236, 241, 246), (206, 216, 228), t) + (255,))
        # 加几条亮色块模拟真实壁纸的干扰
        d.rectangle([0, 0, w, 90], fill=(250, 214, 120, 255))
        d.ellipse([w - 260, 40, w + 60, 320], fill=(120, 190, 255, 255))
    return img


total_w = GAP + len(LEVELS) * (CARD_W + render.PAD * 2 + GAP)
total_h = 2 * (CARD_H + render.PAD * 2 + 60) + GAP
sheet = Image.new("RGB", (total_w, total_h), (18, 20, 24))

for row, kind in enumerate(("dark", "light")):
    y0 = GAP + row * (CARD_H + render.PAD * 2 + 60)
    for col, (name, alpha) in enumerate(LEVELS):
        v = render.CardView(w=CARD_W, h=CARD_H, preset="slate", title=f"文档 · {name}",
                            items=items, alpha=alpha)
        card = render.render_card(v)
        x = GAP + col * (CARD_W + render.PAD * 2 + GAP)
        patch = bg_image(kind, card.width, card.height)
        patch.alpha_composite(card, (0, 0))
        sheet.paste(patch.convert("RGB"), (x, y0))
        d = ImageDraw.Draw(sheet)
        d.text((x + 6, y0 + card.height + 6), f"{name} alpha={alpha}", font=render.font(False, 13),
               fill=(210, 216, 226))

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "opacity_compare.png")
sheet.save(out)
print("saved", out, sheet.size)
