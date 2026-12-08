"""离线预览：把卡片/菜单/提示渲染成 PNG，方便看效果（不弹窗）。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import icons, render, theme, winapi as W

W.co_init()

DESK = os.path.join(os.environ["USERPROFILE"], "Desktop")
names = [n for n in sorted(os.listdir(DESK)) if not n.startswith(".")][:11]
items = []
for n in names:
    p = os.path.join(DESK, n)
    items.append(render.Item(path=p, name=os.path.splitext(n)[0] if not os.path.isdir(p) else n,
                             icon=icons.get_icon(p, render.ICON), is_dir=os.path.isdir(p)))
print("items", len(items))

out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "preview")
os.makedirs(out_dir, exist_ok=True)

cards = []
v = render.CardView(w=340, h=380, preset="slate", title="文档", items=items[:9])
cards.append(("card_normal", render.render_card(v)))
v2 = render.CardView(w=340, h=380, preset="ocean", title="我的文件夹", items=items[:9],
                     hover=2, selected={5})
cards.append(("card_hover", render.render_card(v2)))
v3 = render.CardView(w=340, h=380, preset="slate", title="中转站", items=[])
cards.append(("card_empty", render.render_card(v3)))
v4 = render.CardView(w=340, h=380, preset="violet", title="已折叠的格子", items=items,
                     collapsed=True)
cards.append(("card_collapsed", render.render_card(v4)))
v5 = render.CardView(w=340, h=380, preset="amber", title="拖入高亮", items=items[:6],
                     drag_over=True, hover_title=True, hover_menu=True)
cards.append(("card_drag", render.render_card(v5)))

# 拼一张总览图，深色/浅色背景各一份，方便看透明边缘
for bg_name, bg in (("darkbg", (12, 14, 18)), ("tealbg", (18, 107, 115))):
    sheet = __import__("PIL.Image", fromlist=["Image"]).new("RGB", (1600, 500), bg)
    x = 0
    for name, im in cards:
        sheet.paste(im, (x, 30), im)
        im.save(os.path.join(out_dir, f"{name}.png"))
        x += im.width + 10
    sheet.save(os.path.join(out_dir, f"sheet_{bg_name}.png"))

# 菜单
menu_items = [
    render.MenuItem(label="打开", shortcut="Enter"),
    render.MenuItem(label="打开所在位置"),
    render.MenuItem(sep=True),
    render.MenuItem(label="新建格子", shortcut="Ctrl+N"),
    render.MenuItem(label="自动整理", checked=True),
    render.MenuItem(label="隐藏所有格子", shortcut="Ctrl+H"),
    render.MenuItem(sep=True),
    render.MenuItem(label="删除到回收站", danger=True),
]
w, h = render.menu_layout(menu_items)
menu_img, rects = render.render_menu(menu_items, w)
menu_img.save(os.path.join(out_dir, "menu.png"))
hover_img = render.render_menu_hover(menu_items, w, 0, menu_img)
hover_img.save(os.path.join(out_dir, "menu_hover.png"))
print("menu size", menu_img.size, "rows", rects[:3])

ghost = render.render_ghost("移动 3 个项目")
ghost.save(os.path.join(out_dir, "ghost.png"))
toast = render.render_toast("已加入「文档」")
toast.save(os.path.join(out_dir, "toast.png"))
print("saved to", out_dir)
