"""检查某个文件的两个图标层打分与最终选择。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import icons, scan, winapi as W

W.co_init()
target = sys.argv[1] if len(sys.argv) > 1 else "测试信息.txt"
entries = scan.scan()
path = None
for e in entries:
    if e.name == target or target.lower() in e.name.lower():
        path = e.path
        break
if not path:
    print("没找到", target)
    sys.exit(1)
print("file:", path)
idx, tname = icons._sys_index(path)
print("sysindex:", idx, "type:", tname)

for size in (44, 48):
    a = icons._icon_from_layer(idx, icons.SHIL_EXTRALARGE, 48, size)
    b = icons._icon_from_layer(idx, icons.SHIL_JUMBO, 256, size)
    c = icons._best_icon(idx, size)
    print(f"size={size}: 48层={icons._detail_score(a) if a else 0:.2f} "
          f"256层={icons._detail_score(b) if b else 0:.2f}")
    for label, im in (("48", a), ("256", b), ("chosen", c)):
        if im is not None:
            im.resize((size * 6, size * 6), __import__("PIL.Image", fromlist=["Image"]).NEAREST).save(
                os.path.join(os.path.dirname(os.path.abspath(__file__)), f"dbg_{size}_{label}.png"))
print("saved dbg_*.png")
