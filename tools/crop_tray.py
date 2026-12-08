"""裁剪托盘区域放大，检查桌格托盘图标是否出现。"""
import glob
import os
import sys

from PIL import Image

TEMP = os.path.join(os.path.expanduser("~"), "AppData", "Local", "Temp")
pattern = os.path.join(TEMP, "windows-computer-use-*.png")
files = sorted(glob.glob(pattern), key=os.path.getmtime)
if not files:
    print("没有截图文件")
    sys.exit(1)
src = files[-1]
im = Image.open(src)
scale = im.width / 2560
box = (int(2080 * scale), int(1392 * scale), int(2560 * scale), int(1440 * scale))
crop = im.crop(box).resize(((box[2] - box[0]) * 5, (box[3] - box[1]) * 5), Image.LANCZOS)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tray_crop.png")
crop.save(out)
print("shot", src, im.size, "-> crop", crop.size, out)
