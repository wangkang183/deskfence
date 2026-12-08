"""PIL 渲染层：格子卡片、右键菜单、拖拽幽灵、气泡提示。

所有绘制都是纯函数 + 缓存，输出 RGBA 图像，由 LayeredWindow 整幅贴屏。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from . import theme
from . import winapi as W

S = W.dpi_scale()


def px(v: float) -> int:
    return max(1, int(round(v * S)))


RADIUS = px(theme.RADIUS)
PAD = px(theme.SHADOW_PAD)
TITLE_H = px(theme.TITLE_H)
PAD_X = px(theme.PAD_X)
CELL_W = px(theme.CELL_W)
CELL_H = px(theme.CELL_H)
ICON = px(theme.ICON)
LABEL_GAP = px(theme.LABEL_GAP)
MIN_W = px(theme.MIN_W)
MIN_H = px(theme.MIN_H)

_font_cache: dict[tuple[str, int, int], ImageFont.FreeTypeFont] = {}
_w_cache: dict[tuple[str, int], float] = {}


def font(bold: bool = False, size: int = 12) -> ImageFont.FreeTypeFont:
    """YaHei UI 是微软专门给小字号调过的 face（msyh.ttc 的第二个），比普通 YaHei 更干净。"""
    path = theme.FONT_BOLD if bold else theme.FONT_REG
    index = getattr(theme, "FONT_INDEX", 1)
    key = (path, size, index)
    f = _font_cache.get(key)
    if f is None:
        try:
            f = ImageFont.truetype(path, size, index=index)
        except Exception:
            try:
                f = ImageFont.truetype(path, size, index=0)
            except Exception:
                f = ImageFont.load_default()
        _font_cache[key] = f
    return f


def text_w(text: str, f: ImageFont.FreeTypeFont) -> float:
    key = (text, id(f))
    v = _w_cache.get(key)
    if v is None:
        try:
            v = f.getlength(text)
        except Exception:
            v = len(text) * 7.0
        if len(_w_cache) > 6000:
            _w_cache.clear()
        _w_cache[key] = v
    return v


def ellipsis(text: str, f, max_w: float) -> str:
    if text_w(text, f) <= max_w:
        return text
    dots = "…"
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if text_w(text[:mid] + dots, f) <= max_w:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo] + dots if lo else dots


def _is_cjk(ch: str) -> bool:
    o = ord(ch)
    return (0x2E80 <= o <= 0x9FFF) or (0xAC00 <= o <= 0xD7AF) or (0xF900 <= o <= 0xFAFF)


def wrap_two(text: str, f, max_w: float) -> list[str]:
    """尽量折成两行：西文优先在空格/分隔符处断，中文按字断，第二行超出则省略。"""
    if text_w(text, f) <= max_w:
        return [text]
    lo, hi = 1, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if text_w(text[:mid], f) <= max_w:
            lo = mid
        else:
            hi = mid - 1
    if lo <= 0:
        return [ellipsis(text, f, max_w)]
    cut = lo
    # 回退到更自然的分词边界（只在西文串里回退，避免中文断在半截）
    if cut < len(text) and not _is_cjk(text[cut - 1]) and not _is_cjk(text[cut]):
        best = -1
        for i in range(cut - 1, max(1, cut - 12), -1):
            if text[i - 1] in " _-—·.":
                best = i
                break
        if best > 0:
            cut = best
    first = text[:cut].rstrip()
    rest = text[cut:].lstrip()
    if not rest:
        return [first]
    return [first, ellipsis(rest, f, max_w)]


def rounded_mask(w: int, h: int, r: int, ss: int = 3) -> Image.Image:
    """超采样绘制再缩小，得到抗锯齿的圆角遮罩。"""
    if w <= 0 or h <= 0:
        return Image.new("L", (max(1, w), max(1, h)), 0)
    big = Image.new("L", (w * ss, h * ss), 0)
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([0, 0, w * ss - 1, h * ss - 1], radius=r * ss, fill=255)
    return big.resize((w, h), Image.LANCZOS)


_mask_cache: dict[tuple[int, int, int], Image.Image] = {}


def mask_for(w: int, h: int, r: int) -> Image.Image:
    key = (w, h, r)
    m = _mask_cache.get(key)
    if m is None:
        m = rounded_mask(w, h, r)
        if len(_mask_cache) > 40:
            _mask_cache.clear()
        _mask_cache[key] = m
    return m


@dataclass
class Item:
    path: str
    name: str
    icon: Image.Image
    is_dir: bool = False


@dataclass
class CardView:
    w: int
    h: int
    preset: str = "slate"
    title: str = ""
    items: list[Item] = field(default_factory=list)
    collapsed: bool = False
    scroll: int = 0
    hover: int = -1
    selected: set[int] = field(default_factory=set)
    hover_title: bool = False
    hover_fold: bool = False
    hover_menu: bool = False
    drag_over: bool = False
    alpha: float = 0.95
    resizing: bool = False
    show_scroll: bool = False   # 滚动条只在悬停/滚动时出现
    pressed: int = -1           # 按下的条目下标（按下态）
    pressed_zone: str = ""      # 按下的标题栏按钮：fold / menu
    edge_hint: str = ""         # 光标所在的缩放热区（用于高亮提示）
    fold_t: float = 0.0         # 折叠进度：0=展开，1=收起（箭头跟着转）

    # 布局相关（render 时算出，供命中测试使用）
    cols: int = 1
    grid_x: int = 0
    grid_y: int = 0
    max_scroll: int = 0
    body_h: int = 0


def layout(v: CardView) -> None:
    inner = max(CELL_W, v.w - PAD_X * 2)
    v.cols = max(1, inner // CELL_W)
    v.grid_x = PAD_X + (inner - v.cols * CELL_W) // 2
    v.grid_y = TITLE_H + px(6)
    v.body_h = max(0, v.h - TITLE_H - px(6))
    rows = math.ceil(len(v.items) / v.cols) if v.items else 0
    content = rows * CELL_H
    v.max_scroll = max(0, content - v.body_h)
    v.scroll = max(0, min(v.scroll, v.max_scroll))


def cell_at(v: CardView, x: int, y: int) -> int:
    """卡片内坐标 → 项目下标，-1 表示空白。"""
    if v.collapsed or not v.items:
        return -1
    if y < v.grid_y or x < v.grid_x:
        return -1
    col = (x - v.grid_x) // CELL_W
    row = (y - v.grid_y + v.scroll) // CELL_H
    if col < 0 or col >= v.cols or row < 0:
        return -1
    idx = row * v.cols + col
    return idx if 0 <= idx < len(v.items) else -1


def _base_card(w: int, h: int, preset_key: str, alpha: float) -> Image.Image:
    """卡片底：投影 + 渐变body + 描边 + 顶部高光（尺寸已含 PAD）。

    半透明时投影只画在卡片外面，否则会透到卡片里、边缘发脏。
    """
    p = theme.preset(preset_key)
    W2, H2 = w + PAD * 2, h + PAD * 2
    canvas = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))

    # 投影（只在卡片外侧）
    sm = Image.new("L", (W2, H2), 0)
    ImageDraw.Draw(sm).rounded_rectangle(
        [PAD + 1, PAD + theme.SHADOW_DY, PAD + w - 1, PAD + h - 1 + theme.SHADOW_DY],
        radius=RADIUS, fill=theme.SHADOW_ALPHA)
    sm = sm.filter(ImageFilter.GaussianBlur(theme.SHADOW_BLUR))
    if alpha < 0.999:
        hole = Image.new("L", (W2, H2), 0)
        body_a = mask_for(w, h, RADIUS).point(lambda v: int(v * alpha))
        hole.paste(body_a, (PAD, PAD))
        hole = ImageChops.invert(hole)
        sm = ImageChops.multiply(sm, hole)
    shadow = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    shadow.putalpha(sm)
    canvas = Image.alpha_composite(canvas, shadow)

    # 渐变 body（半透明时整体压暗一点，抵消亮壁纸透过来的亮度）
    darken = 1.0 - 0.35 * (1.0 - alpha)
    top = tuple(int(c * darken) for c in p["top"])
    bottom = tuple(int(c * darken) for c in p["bottom"])
    ramp = [i / max(1, h - 1) for i in range(h)]
    body = Image.new("RGBA", (w, h))
    row = Image.new("RGBA", (w, 1))
    draw_row = ImageDraw.Draw(row, "RGBA")
    for y_i, t in enumerate(ramp):
        c = theme.mix(top, bottom, t)
        draw_row.rectangle([0, 0, w, 1], fill=c + (int(255 * alpha),))
        body.paste(row, (0, y_i))
    body.putalpha(Image.composite(body.getchannel("A"), Image.new("L", (w, h), 0),
                                  mask_for(w, h, RADIUS)))

    # 描边（随透明度一起减淡，免得半透明时像贴了条亮线）
    # 注意：不要再画"顶部内高光"那条 1px 白线——在圆角处会被截断，
    # 看起来像卡片顶上贴了一条缝，很脏。
    bd = ImageDraw.Draw(body, "RGBA")
    border_a = int(min(255, 235 * max(0.60, alpha)))
    bd.rounded_rectangle([0, 0, w - 1, h - 1], radius=RADIUS,
                         outline=theme.with_alpha(p["border"], border_a), width=1)
    canvas.alpha_composite(body, (PAD, PAD))
    return canvas


_base_cache: dict[tuple, Image.Image] = {}


def base_card(w: int, h: int, preset_key: str, alpha: float) -> Image.Image:
    key = (w, h, preset_key, round(alpha, 2))
    img = _base_cache.get(key)
    if img is None:
        img = _base_card(w, h, preset_key, alpha)
        if len(_base_cache) > 24:
            _base_cache.clear()
        _base_cache[key] = img
    return img


def draw_text(d: ImageDraw.ImageDraw, xy, text: str, f, fill, anchor: str = "lm",
              shadow: bool = False, shadow_alpha: int = 80):
    """画文字。

    - 垂直居中按**墨迹框**算（PIL 的 "lm" 是按行框算的，中文字形会整体偏下）
    - 阴影只在半透明时用，且往下偏 1px 而不是右下各 1px：斜投影会把 13px 的小字糊成一团
    """
    if not text:
        return
    if anchor in ("lm", "mm"):
        try:
            _, t, _, b = f.getbbox(text)
            xy = (xy[0], xy[1] - (t + b) / 2)
        except Exception:
            pass
        anchor = "la" if anchor == "lm" else "ma"
    if shadow:
        d.text((xy[0], xy[1] + 1), text, font=f, fill=(0, 0, 0, shadow_alpha), anchor=anchor)
    d.text(xy, text, font=f, fill=fill, anchor=anchor)


def draw_chevron(d: ImageDraw.ImageDraw, cx: float, cy: float, half_w: float, half_h: float,
                 angle_deg: float, color, thick: int):
    """圆头折线箭头，可按角度旋转（折叠动画时跟着转，而不是突然跳）。"""
    rad = angle_deg * math.pi / 180.0
    cos_a, sin_a = math.cos(rad), math.sin(rad)
    base = [(-half_w, -half_h), (0.0, half_h), (half_w, -half_h)]
    pts = []
    for bx, by in base:
        pts.append((cx + bx * cos_a - by * sin_a, cy + bx * sin_a + by * cos_a))
    d.line(pts, fill=color, width=thick, joint="curve")
    r = thick / 2
    for px_, py_ in (pts[0], pts[2]):
        d.ellipse([px_ - r, py_ - r, px_ + r, py_ + r], fill=color)


def _dashed_round_rect(d: ImageDraw.ImageDraw, box, radius: int, color, dash: int = 6,
                       gap: int = 5, width: int = 1):
    """虚线圆角矩形（PIL 没有直接支持，用四条边+四角近似）。"""
    x0, y0, x1, y1 = box

    def seg(pts):
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            length = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
            if length <= 0:
                continue
            step = 0
            while step < length:
                t0, t1 = step / length, min(1.0, (step + dash) / length)
                d.line([ax + (bx - ax) * t0, ay + (by - ay) * t0,
                        ax + (bx - ax) * t1, ay + (by - ay) * t1], fill=color, width=width)
                step += dash + gap

    r = radius
    seg([(x0 + r, y0), (x1 - r, y0)])
    seg([(x0 + r, y1), (x1 - r, y1)])
    seg([(x0, y0 + r), (x0, y1 - r)])
    seg([(x1, y0 + r), (x1, y1 - r)])


def render_card(v: CardView) -> Image.Image:
    layout(v)
    p = theme.preset(v.preset)
    img = base_card(v.w, v.h, v.preset, v.alpha).copy()
    ox, oy = PAD, PAD  # 卡片坐标 → 图像坐标

    # 半透明的底色/描边单独画在一层上再合成。
    # 直接在 RGBA 图上画会"替换"像素的 alpha（20/64 这种值会让那块比卡片还透明，
    # 看起来像一块发白的斑），PIL 只有在 RGB 目标上才会自动混合。
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)

    # ---- 缩放手柄提示：光标落在热区时，沿那条边亮一条强调色细线
    if v.edge_hint and not v.collapsed:
        acc_hint = theme.with_alpha(p["accent"], 165)
        x0, y0 = ox, oy
        x1, y1 = ox + v.w, oy + v.h
        if v.edge_hint in ("e", "se"):
            od.line([x1 - px(1.5), y0 + TITLE_H, x1 - px(1.5), y1 - px(1.5)],
                    fill=acc_hint, width=px(3))
        if v.edge_hint in ("w", "sw"):
            od.line([x0 + px(1.5), y0 + TITLE_H, x0 + px(1.5), y1 - px(1.5)],
                    fill=acc_hint, width=px(3))
        if v.edge_hint in ("s", "se", "sw"):
            od.line([x0 + px(2), y1 - px(1.5), x1 - px(2), y1 - px(1.5)],
                    fill=acc_hint, width=px(3))

    # ---- 标题栏
    cy = oy + TITLE_H // 2
    acc = p["accent"]
    # 标题左侧：强调色圆点 + 一圈很淡的光晕
    od.ellipse([ox + PAD_X - px(3.5), cy - px(5), ox + PAD_X + px(6.5), cy + px(5)],
               fill=theme.with_alpha(acc, 34))
    od.ellipse([ox + PAD_X - px(1), cy - px(2.6), ox + PAD_X + px(4.2), cy + px(2.6)],
               fill=theme.with_alpha(acc, 255))
    f_title = font(True, px(theme.FS_TITLE))
    tx = ox + PAD_X + px(12)
    # 标题可用宽度：左右内边距 + 右侧折叠/更多两个按钮的地盘
    title = ellipsis(v.title, f_title, max(px(30), v.w - PAD_X * 2 - px(96)))
    draw_text(od, (tx, cy), title, f_title, theme.TEXT_TITLE)

    # 折叠箭头：圆头折线，随折叠进度旋转（0°=展开朝下，180°=收起朝上）
    cxi = ox + v.w - px(24)
    if v.hover_fold or v.pressed_zone == "fold":
        od.rounded_rectangle([cxi - px(14), cy - px(14), cxi + px(14), cy + px(14)],
                             radius=px(10),
                             fill=(0, 0, 0, 40) if v.pressed_zone == "fold" else (255, 255, 255, 26))
    col = (255, 255, 255, 235) if (v.hover_fold or v.pressed_zone == "fold") else theme.TEXT_COUNT
    draw_chevron(od, cxi, cy + px(0.5), px(4.6), px(2.6), 180.0 * v.fold_t, col, max(2, px(1.6)))

    # 更多按钮
    if v.hover_menu or v.pressed_zone == "menu":
        mx = ox + v.w - px(54)
        od.rounded_rectangle([mx - px(14), cy - px(14), mx + px(14), cy + px(14)],
                             radius=px(10),
                             fill=(0, 0, 0, 40) if v.pressed_zone == "menu" else (255, 255, 255, 26))
        for i in (-1, 0, 1):
            od.ellipse([mx + i * px(4.5) - px(1.3), cy - px(1.3),
                        mx + i * px(4.5) + px(1.3), cy + px(1.3)], fill=(230, 234, 242, 235))

    # ---- 分隔线（两端渐隐的感觉：画三段不同透明度）
    if not v.collapsed:
        y_sep = oy + TITLE_H
        x0 = ox + PAD_X - px(3)
        x1 = ox + v.w - PAD_X + px(3)
        od.line([x0, y_sep, x1, y_sep], fill=(255, 255, 255, 14))
        od.line([x0 + (x1 - x0) * 0.18, y_sep, x0 + (x1 - x0) * 0.82, y_sep],
                fill=(255, 255, 255, 10))

    img = Image.alpha_composite(img, overlay)
    d = ImageDraw.Draw(img)

    if v.collapsed:
        return img

    # ---- 空状态：虚线框 + 圆形加号 + 提示
    if not v.items:
        bx0, by0 = ox + PAD_X + px(10), oy + TITLE_H + px(18)
        bx1, by1 = ox + v.w - PAD_X - px(10), oy + v.h - px(18)
        if bx1 - bx0 > px(60) and by1 - by0 > px(60):
            ov2 = Image.new("RGBA", img.size, (0, 0, 0, 0))
            o2 = ImageDraw.Draw(ov2)
            _dashed_round_rect(o2, [bx0, by0, bx1, by1], radius=px(12),
                               color=(255, 255, 255, 22), dash=px(6), gap=px(5))
            ccx, ccy = (bx0 + bx1) / 2, (by0 + by1) / 2 - px(10)
            o2.ellipse([ccx - px(13), ccy - px(13), ccx + px(13), ccy + px(13)],
                       outline=(255, 255, 255, 30), width=px(1.3))
            o2.line([ccx - px(6), ccy, ccx + px(6), ccy], fill=(255, 255, 255, 70), width=px(1.4))
            o2.line([ccx, ccy - px(6), ccx, ccy + px(6)], fill=(255, 255, 255, 70), width=px(1.4))
            img = Image.alpha_composite(img, ov2)
            d = ImageDraw.Draw(img)
            f_hint = font(False, px(theme.FS_HINT))
            hint = "把文件拖进来"
            hw = text_w(hint, f_hint)
            draw_text(d, (ccx - hw / 2, ccy + px(24)), hint, f_hint, theme.TEXT_COUNT,
                      anchor="la")

    # ---- 项目网格
    f_item = font(False, px(theme.FS_ITEM))
    item_area_top = oy + v.grid_y
    item_area_bottom = oy + v.h - px(6)
    area_h = item_area_bottom - item_area_top
    if area_h < px(10):
        return img
    # 在临时画布上绘制项目，再贴回，实现滚动裁剪
    tmp = Image.new("RGBA", (v.cols * CELL_W, area_h), (0, 0, 0, 0))
    # 底色（悬停/选中/按下/标签暗色带）同样先画在独立图层上再合成
    bg = Image.new("RGBA", tmp.size, (0, 0, 0, 0))
    bgd = ImageDraw.Draw(bg)
    for idx in range(len(v.items)):
        row, col = divmod(idx, v.cols)
        cx = col * CELL_W
        cyy = row * CELL_H - v.scroll
        if cyy + CELL_H < 0 or cyy > tmp.height:
            continue
        if idx == v.hover:
            bgd.rounded_rectangle([cx + px(3), cyy + px(2), cx + CELL_W - px(3), cyy + CELL_H - px(6)],
                                  radius=px(10), fill=theme.HOVER_BG)
        if idx in v.selected:
            bgd.rounded_rectangle([cx + px(3), cyy + px(2), cx + CELL_W - px(3), cyy + CELL_H - px(6)],
                                  radius=px(10), fill=theme.with_alpha(p["accent"], 30),
                                  outline=theme.with_alpha(p["accent"], 130), width=max(1, px(1.5)))
        if idx == v.pressed:
            bgd.rounded_rectangle([cx + px(3), cyy + px(2), cx + CELL_W - px(3), cyy + CELL_H - px(6)],
                                  radius=px(10), fill=(0, 0, 0, 46))
    tmp = Image.alpha_composite(tmp, bg)
    td = ImageDraw.Draw(tmp)
    for idx, it in enumerate(v.items):
        row, col = divmod(idx, v.cols)
        cx = col * CELL_W
        cyy = row * CELL_H - v.scroll
        if cyy + CELL_H < 0 or cyy > tmp.height:
            continue
        ic = it.icon
        if ic.size != (ICON, ICON):
            ic = ic.resize((ICON, ICON), Image.LANCZOS)
        # 悬停时图标轻微上浮 1px，配合底色形成"抬起"的感觉；按下时下压 1px
        pressed = (idx == v.pressed) if hasattr(v, "pressed") else False
        lift = 1 if pressed else (-1 if idx == v.hover else 0)
        tmp.alpha_composite(ic, (cx + (CELL_W - ICON) // 2, max(0, cyy + px(6) + lift)))
        lines = wrap_two(it.name, f_item, CELL_W - px(10))
        ty = cyy + px(6) + ICON + LABEL_GAP
        # 半透明时在标签下面铺一层很淡的暗色带，保证亮壁纸下也读得清
        if v.alpha < 0.85 and lines:
            scrim_a = int(120 * (1.0 - v.alpha))
            if scrim_a > 0:
                sc = Image.new("RGBA", tmp.size, (0, 0, 0, 0))
                ImageDraw.Draw(sc).rounded_rectangle(
                    [cx + px(4), ty - px(2), cx + CELL_W - px(4),
                     ty + px(16) * min(2, len(lines)) + px(2)],
                    radius=px(6), fill=(0, 0, 0, scrim_a))
                tmp = Image.alpha_composite(tmp, sc)
                td = ImageDraw.Draw(tmp)
        fg = theme.TEXT_ITEM_HOT if (idx == v.hover or pressed) else theme.TEXT_ITEM
        for li, line in enumerate(lines[:2]):
            lw = text_w(line, f_item)
            draw_text(td, (cx + (CELL_W - lw) / 2, ty + li * px(16)), line, f_item, fg,
                      anchor="la")
    img.alpha_composite(tmp, (ox + v.grid_x, item_area_top))

    # ---- 滚动条（只在悬停/滚动时出现，避免常驻干扰）
    if v.max_scroll > 0 and v.show_scroll:
        ov3 = Image.new("RGBA", img.size, (0, 0, 0, 0))
        s3 = ImageDraw.Draw(ov3)
        track_x = ox + v.w - px(7)
        track_top = oy + TITLE_H + px(8)
        track_bot = oy + v.h - px(8)
        track_h = track_bot - track_top
        s3.rounded_rectangle([track_x, track_top, track_x + px(3), track_bot],
                             radius=px(2), fill=(255, 255, 255, 24))
        ratio = v.body_h / (v.body_h + v.max_scroll)
        thumb_h = max(px(24), int(track_h * ratio))
        t = v.scroll / v.max_scroll if v.max_scroll else 0
        thumb_y = track_top + int((track_h - thumb_h) * t)
        s3.rounded_rectangle([track_x, thumb_y, track_x + px(3), thumb_y + thumb_h],
                             radius=px(2), fill=(255, 255, 255, 84))
        img = Image.alpha_composite(img, ov3)

    # ---- 拖拽悬停高亮
    if v.drag_over:
        hl = Image.new("RGBA", (v.w, v.h), (0, 0, 0, 0))
        hd = ImageDraw.Draw(hl)
        hd.rounded_rectangle([1, 1, v.w - 2, v.h - 2], radius=RADIUS,
                             outline=theme.with_alpha(p["accent"], 255), width=px(2))
        hl.putalpha(Image.composite(hl.getchannel("A"), Image.new("L", (v.w, v.h), 0),
                                    mask_for(v.w, v.h, RADIUS)))
        img.alpha_composite(hl, (ox, oy))
    return img


# ------------------------------------------------------------------ 菜单
@dataclass
class MenuItem:
    label: str = ""
    action: str = ""
    enabled: bool = True
    checked: bool = False
    danger: bool = False
    sep: bool = False
    shortcut: str = ""
    swatch: tuple | None = None          # 左侧色块（配色选项用）
    header: bool = False                 # 分组标题（不可点）
    submenu: list | None = None          # 点开后在同一个菜单里展开


MENU_ROW = px(36)
MENU_HEAD = px(26)
MENU_PAD = px(8)
MENU_SEP = px(12)
MENU_RADIUS = px(12)


def _row_h(it: "MenuItem") -> int:
    return MENU_SEP if it.sep else (MENU_HEAD if it.header else MENU_ROW)


def menu_layout(items: list[MenuItem]) -> tuple[int, int]:
    f = font(False, px(theme.FS_MENU))
    f_head = font(False, px(theme.FS_COUNT))
    w = px(100)
    for it in items:
        if it.sep:
            continue
        if it.header:
            w = max(w, int(text_w(it.label, f_head)) + px(60))
            continue
        extra = px(20) if it.swatch else 0
        w = max(w, int(text_w(it.label, f)) + px(92) + extra + int(text_w(it.shortcut, f)))
    h = MENU_PAD * 2 + sum(_row_h(it) for it in items)
    return w, h


def render_menu(items: list[MenuItem], width: int) -> tuple[Image.Image, list[tuple[int, int, int, int]]]:
    """返回菜单图像与每项的可点击矩形（窗口坐标）。"""
    f = font(False, px(theme.FS_MENU))
    f_head = font(False, px(theme.FS_COUNT))
    h = MENU_PAD * 2 + sum(_row_h(it) for it in items)
    W2, H2 = width + PAD * 2, h + PAD * 2
    img = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    sm = Image.new("L", (W2, H2), 0)
    ImageDraw.Draw(sm).rounded_rectangle(
        [PAD + 1, PAD + theme.SHADOW_DY, PAD + width - 1, PAD + h - 1 + theme.SHADOW_DY],
        radius=MENU_RADIUS, fill=175)
    sm = sm.filter(ImageFilter.GaussianBlur(theme.SHADOW_BLUR))
    shadow = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    shadow.putalpha(sm)
    img = Image.alpha_composite(img, shadow)

    body = Image.new("RGBA", (width, h), (30, 33, 39, 252))
    body.putalpha(Image.composite(body.getchannel("A"), Image.new("L", (width, h), 0),
                                  mask_for(width, h, MENU_RADIUS)))
    bd = ImageDraw.Draw(body, "RGBA")
    bd.rounded_rectangle([0, 0, width - 1, h - 1], radius=MENU_RADIUS,
                         outline=(82, 90, 103, 240), width=1)
    img.alpha_composite(body, (PAD, PAD))

    d = ImageDraw.Draw(img, "RGBA")
    rects: list[tuple[int, int, int, int]] = []
    y = PAD + MENU_PAD
    for it in items:
        if it.sep:
            d.line([PAD + px(10), y + MENU_SEP // 2, PAD + width - px(10), y + MENU_SEP // 2],
                   fill=(255, 255, 255, 20))
            rects.append((0, 0, 0, 0))
            y += MENU_SEP
            continue
        if it.header:
            rects.append((0, 0, 0, 0))
            d.text((PAD + px(20), y + MENU_HEAD // 2), it.label, font=f_head,
                   fill=theme.TEXT_FAINT, anchor="lm")
            y += MENU_HEAD
            continue
        rects.append((PAD + MENU_PAD, y, PAD + width - MENU_PAD, y + MENU_ROW))
        mid = y + MENU_ROW // 2
        col = theme.TEXT_DANGER if it.danger else ((231, 235, 242, 255) if it.enabled
                                                   else theme.TEXT_FAINT)
        if it.checked:
            cx = PAD + px(20)
            d.line([cx - px(4), mid, cx - px(1), mid + px(3)],
                   fill=theme.TEXT_ACCENT, width=px(1.9))
            d.line([cx - px(1), mid + px(3), cx + px(5), mid - px(4)],
                   fill=theme.TEXT_ACCENT, width=px(1.9))
        label_x = PAD + (px(52) if it.swatch else px(36))
        if it.swatch:
            # 色块：一颗带描边的圆点，颜色用该配色的强调色
            sx = PAD + px(34)
            d.ellipse([sx - px(6), mid - px(6), sx + px(6), mid + px(6)],
                      fill=theme.with_alpha(it.swatch, 255),
                      outline=(255, 255, 255, 46), width=1)
        draw_text(d, (label_x, mid), it.label, f, col)
        if it.shortcut:
            d.text((PAD + width - px(14), mid), it.shortcut, font=f,
                   fill=theme.TEXT_FAINT, anchor="rm")
        y += MENU_ROW
    return img, rects


def render_menu_hover(items: list[MenuItem], width: int, index: int,
                      img: Image.Image) -> Image.Image:
    if not (0 <= index < len(items)) or items[index].sep or items[index].header:
        return img
    out = img.copy()
    y = PAD + MENU_PAD
    for i, it in enumerate(items):
        rh = _row_h(it)
        if i == index:
            hl = Image.new("RGBA", (width, rh), (0, 0, 0, 0))
            hd = ImageDraw.Draw(hl)
            hd.rounded_rectangle([MENU_PAD - px(1), px(1), width - MENU_PAD + px(1),
                                  rh - px(1)], radius=px(8), fill=(255, 255, 255, 30))
            out.alpha_composite(hl, (PAD, y))
            break
        y += rh
    return out


# ------------------------------------------------------------------ 拖拽幽灵 / 提示条
def render_ghost(text: str) -> Image.Image:
    f = font(False, px(theme.FS_MENU))
    w = int(text_w(text, f)) + px(30)
    h = px(30)
    img = Image.new("RGBA", (w + PAD, h + PAD), (0, 0, 0, 0))
    sm = Image.new("L", (w + PAD, h + PAD), 0)
    ImageDraw.Draw(sm).rounded_rectangle([PAD // 2, PAD // 2, PAD // 2 + w, PAD // 2 + h],
                                         radius=h // 2, fill=150)
    sm = sm.filter(ImageFilter.GaussianBlur(px(6)))
    sh = Image.new("RGBA", (w + PAD, h + PAD), (0, 0, 0, 0))
    sh.putalpha(sm)
    img = Image.alpha_composite(img, sh)
    body = Image.new("RGBA", (w, h), (40, 68, 118, 240))
    body.putalpha(Image.composite(body.getchannel("A"), Image.new("L", (w, h), 0),
                                  mask_for(w, h, h // 2)))
    d = ImageDraw.Draw(body)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2, outline=(140, 180, 255, 200), width=1)
    d.text((w / 2, h / 2), text, font=f, fill=(240, 245, 255, 255), anchor="mm")
    img.alpha_composite(body, (PAD // 2, PAD // 2))
    return img


def render_toast(text: str) -> Image.Image:
    f = font(False, px(13))
    dot = px(6)
    w = int(text_w(text, f)) + px(40) + dot + px(8)
    h = px(40)
    img = Image.new("RGBA", (w + PAD, h + PAD), (0, 0, 0, 0))
    sm = Image.new("L", (w + PAD, h + PAD), 0)
    ImageDraw.Draw(sm).rounded_rectangle([PAD // 2, PAD // 2 + px(3), PAD // 2 + w,
                                          PAD // 2 + h + px(3)], radius=px(12), fill=160)
    sm = sm.filter(ImageFilter.GaussianBlur(px(8)))
    sh = Image.new("RGBA", (w + PAD, h + PAD), (0, 0, 0, 0))
    sh.putalpha(sm)
    img = Image.alpha_composite(img, sh)
    body = Image.new("RGBA", (w, h), (30, 34, 41, 246))
    body.putalpha(Image.composite(body.getchannel("A"), Image.new("L", (w, h), 0),
                                  mask_for(w, h, px(12))))
    d = ImageDraw.Draw(body)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=px(12),
                        outline=(92, 102, 118, 225), width=1)
    # 左侧一颗强调色小圆点，让提示更"有归属感"
    cx = px(18)
    d.ellipse([cx - dot, h / 2 - dot, cx + dot, h / 2 + dot],
              fill=theme.with_alpha(theme.preset("slate")["accent"], 255))
    d.text((cx + dot + px(8), h / 2), text, font=f, fill=(234, 239, 247, 255), anchor="lm")
    img.alpha_composite(body, (PAD // 2, PAD // 2))
    return img


def render_guide(length: int, vertical: bool = True) -> Image.Image:
    """对齐参考线：1px 实线 + 两侧极淡的光晕。"""
    thick = px(5)
    if vertical:
        img = Image.new("RGBA", (thick, length), (0, 0, 0, 0))
        d = ImageDraw.Draw(img, "RGBA")
        mid = thick // 2
        d.line([mid - 1, 0, mid - 1, length], fill=(120, 190, 255, 70))
        d.line([mid, 0, mid, length], fill=(160, 210, 255, 230))
        d.line([mid + 1, 0, mid + 1, length], fill=(120, 190, 255, 70))
    else:
        img = Image.new("RGBA", (length, thick), (0, 0, 0, 0))
        d = ImageDraw.Draw(img, "RGBA")
        mid = thick // 2
        d.line([0, mid - 1, length, mid - 1], fill=(120, 190, 255, 70))
        d.line([0, mid, length, mid], fill=(160, 210, 255, 230))
        d.line([0, mid + 1, length, mid + 1], fill=(120, 190, 255, 70))
    return img
