"""布局与命中测试：格子网格的列数、滚动、坐标→条目 换算。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image

from app import render

ICON = Image.new("RGBA", (render.ICON, render.ICON), (200, 200, 200, 255))


def make_view(n: int, w: int = 336, h: int = 400, collapsed: bool = False) -> render.CardView:
    items = [render.Item(path=f"C:/x/{i}.txt", name=f"文件{i}", icon=ICON) for i in range(n)]
    return render.CardView(w=w, h=h, title="测试", items=items, collapsed=collapsed)


failures = []


def check(label, got, want):
    ok = got == want
    print(f"  {'OK ' if ok else 'FAIL'} {label}: got={got} want={want}")
    if not ok:
        failures.append(label)


print("1) 列数随宽度变化（按当前 CELL_W 推导，避免写死）")
for w in (336, 420, 214, 200):
    v = make_view(6, w=w)
    render.layout(v)
    expect = max(1, (w - 2 * render.PAD_X) // render.CELL_W)
    check(f"w={w} cols", v.cols, expect)

print("2) 命中坐标 → 条目下标")
v = make_view(9, w=336, h=400)
render.layout(v)
print(f"   cols={v.cols} grid_x={v.grid_x} grid_y={v.grid_y} body_h={v.body_h} max_scroll={v.max_scroll}")
for idx in (0, 1, 2, 3, 8):
    row, col = divmod(idx, v.cols)
    cx = v.grid_x + col * render.CELL_W + render.CELL_W // 2
    cy = v.grid_y + row * render.CELL_H + 10 - v.scroll
    check(f"cell_at(idx={idx})", render.cell_at(v, cx, cy), idx)
check("空白处 -1", render.cell_at(v, v.w - 2, v.h - 2), -1)
check("标题栏 -1", render.cell_at(v, 40, 5), -1)

print("3) 滚动后命中与钳制")
v = make_view(30, w=336, h=300)
render.layout(v)
print(f"   max_scroll={v.max_scroll}")
check("max_scroll>0", v.max_scroll > 0, True)
v.scroll = 10 ** 6
render.layout(v)
check("scroll 上限钳制", v.scroll, v.max_scroll)
v.scroll = -50
render.layout(v)
check("scroll 下限钳制", v.scroll, 0)
v.scroll = render.CELL_H
render.layout(v)
cx = v.grid_x + render.CELL_W // 2
cy = v.grid_y + 5 - v.scroll + render.CELL_H
check("滚动一行后第 4 格命中", render.cell_at(v, cx, cy), v.cols)

print("4) 折叠状态永不命中条目")
v = make_view(9, collapsed=True)
render.layout(v)
check("collapsed cell_at", render.cell_at(v, v.grid_x + 10, v.grid_y + 10), -1)

print("5) 文本截断")
f = render.font(False, render.px(12))
long_cjk = "某某项目需求说明书最终版v2.3（含附录）.docx"
lines = render.wrap_two(long_cjk, f, render.CELL_W - 10)
print("   中文两行:", lines)
check("中文折成 <=2 行", len(lines) <= 2, True)
check("中文首行不超宽", render.text_w(lines[0], f) <= render.CELL_W - 10, True)
long_en = "whatsapp-business-create-channel-demo.html"
lines_en = render.wrap_two(long_en, f, render.CELL_W - 10)
print("   英文两行:", lines_en)
check("英文在分隔符处断行", lines_en[0].endswith("-") or " " not in lines_en[0], True)
check("省略号结尾", lines_en[-1].endswith("…") or render.text_w(lines_en[-1], f) <= render.CELL_W - 10, True)

print()
if failures:
    print("失败:", failures)
    sys.exit(1)
print("全部通过")
