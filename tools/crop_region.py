"""裁剪最新一张桌面截图里的指定物理坐标区域并放大，用于肉眼核对渲染效果。"""
import glob
import os
import sys

from PIL import Image

TEMP = os.path.join(os.path.expanduser("~"), "AppData", "Local", "Temp")
files = sorted(glob.glob(os.path.join(TEMP, "windows-computer-use-*.png")), key=os.path.getmtime)
if not files:
    raise SystemExit("没有截图")
src = files[-1]
im = Image.open(src)
scale = im.width / 2560.0
x1, y1, x2, y2 = (int(v) for v in sys.argv[1:5])
zoom = float(sys.argv[5]) if len(sys.argv) > 5 else 2.0
box = (int(x1 * scale), int(y1 * scale), int(x2 * scale), int(y2 * scale))
crop = im.crop(box)
crop = crop.resize((int(crop.width * zoom), int(crop.height * zoom)), Image.LANCZOS)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "crop_zoom.png")
crop.save(out)
print(f"{src} -> {out} {crop.size}")
