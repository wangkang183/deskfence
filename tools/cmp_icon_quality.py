"""对比图标来源清晰度：48px 层 / 256px 层 / 自动挑选结果。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageDraw

from app import icons, render, scan, winapi as W

W.co_init()
entries = scan.scan()
picks = []
for e in entries:
    low = e.name.lower()
    if low.endswith(".lnk") and len(picks) < 3:
        picks.append(e)
    elif low.endswith((".txt", ".md")) and len(picks) < 5:
        picks.append(e)
    elif low.endswith((".pdf", ".docx", ".html")) and len(picks) < 8:
        picks.append(e)
    elif e.is_dir and len(picks) < 10:
        picks.append(e)
picks = picks[:8]

SIZE = 48
cell_w, cell_h = 84, 100
labels = ["48px 原生层", "256px 层", "当前采用"]
f_label = render.font(True, 12)
sheet = Image.new("RGBA", (10 + cell_w * 3 + 190, 26 + cell_h * len(picks)), (26, 29, 34, 255))
d = ImageDraw.Draw(sheet)
for j, lab in enumerate(labels):
    d.text((10 + j * cell_w, 4), lab, font=f_label, fill=(170, 178, 190, 255))

for i, e in enumerate(picks):
    y = 26 + i * cell_h
    idx, _ = icons._sys_index(e.path)
    a = icons._icon_from_layer(idx, icons.SHIL_EXTRALARGE, 48, SIZE)
    b = icons._icon_from_layer(idx, icons.SHIL_JUMBO, 256, SIZE)
    c = icons._best_icon(idx, SIZE)
    for j, img in enumerate((a, b, c)):
        if img is not None:
            sheet.alpha_composite(img, (10 + j * cell_w, y))
    sa = icons._detail_score(a) if a else 0
    sb = icons._detail_score(b) if b else 0
    d.text((10 + 3 * cell_w, y + 4), f"细节 {sa:.1f} / {sb:.1f}", font=render.font(False, 11),
           fill=(150, 158, 170, 255))
    d.text((10 + 3 * cell_w, y + 22), e.name[:14], font=render.font(False, 11),
           fill=(200, 206, 216, 255))
    print(f"{e.name[:24]:26s} 48层={sa:5.2f} 256层={sb:5.2f}")

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon_quality.png")
sheet.resize((sheet.width * 2, sheet.height * 2), Image.NEAREST).save(out)
print("saved", out)
