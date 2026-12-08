"""生成应用图标（多尺寸 .ico），风格与格子系统一致。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageDraw

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
SIZES = [16, 24, 32, 48, 64, 128, 256]


def draw_icon(size: int) -> Image.Image:
    ss = 4  # 超采样
    s = size * ss
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = int(s * 0.22)
    # 背景渐变（上深下浅的蓝）
    top, bottom = (74, 141, 255), (32, 84, 209)
    grad = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(s):
        t = y / max(1, s - 1)
        c = tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        gd.line([(0, y), (s, y)], fill=c + (255,))
    # 顶部高光画在渐变层上（PIL 的 ImageDraw 不做 alpha 混合，必须给不透明色），
    # 随后整体被圆角遮罩裁掉，不会溢出轮廓
    gd.rounded_rectangle([int(s * 0.06), int(s * 0.03), int(s * 0.94), int(s * 0.45)],
                         radius=r, fill=(102, 162, 255, 255))
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, s - 1, s - 1], radius=r, fill=255)
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)
    # 四个格子（后面的稍暗，制造层次）；全部不透明，避免小尺寸下发灰
    tones = [[(255, 255, 255), (226, 234, 247)], [(238, 244, 252), (206, 217, 235)]]
    pad = int(s * 0.19)
    gap = max(1, int(s * 0.06))
    cell = (s - pad * 2 - gap) // 2
    for row in range(2):
        for col in range(2):
            x = pad + col * (cell + gap)
            y = pad + row * (cell + gap)
            d.rounded_rectangle([x, y, x + cell, y + cell], radius=max(1, cell // 4),
                                fill=tones[row][col] + (255,))
    img = img.resize((size, size), Image.LANCZOS)
    return img


def main() -> int:
    big = draw_icon(256)
    ico = os.path.join(OUT_DIR, "icon.ico")
    big.save(ico, sizes=[(s, s) for s in SIZES])
    png = os.path.join(OUT_DIR, "icon.png")
    big.save(png)
    print("saved", ico, png)
    # 附带一张放大预览，方便肉眼核对
    preview = Image.new("RGBA", (256 * 3 + 40, 256 + 20), (24, 26, 31, 255))
    for i, sz in enumerate((16, 48, 128)):
        im = draw_icon(sz).resize((sz * 2, sz * 2), Image.NEAREST)
        preview.alpha_composite(im, (10 + i * 160, 10))
    preview.save(os.path.join(OUT_DIR, "icon_preview.png"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
