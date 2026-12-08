"""视觉设计令牌：颜色、尺寸、字体、预设配色。

所有尺寸都以 96 DPI 下的物理像素为单位，渲染时再乘 DPI 缩放。
"""
from __future__ import annotations

# ---------------------------------------------------------------- 几何
DPI_BASE = 96.0
RADIUS = 16          # 卡片圆角
SHADOW_PAD = 24      # 卡片外部投影留白（窗口比卡片大这么多）
SHADOW_ALPHA = 150
SHADOW_BLUR = 10
SHADOW_DY = 5

TITLE_H = 40         # 标题栏高度
PAD_X = 12           # 卡片左右内边距
PAD_TOP = 8
CELL_W = 88          # 图标格宽
CELL_H = 96          # 图标格高
ICON = 48            # 图标尺寸（与系统 SHIL_EXTRALARGE 原生 48px 对齐，避免任何缩放）
LABEL_GAP = 8
GRIP = 16            # 右下角缩放手柄感应区

MIN_W = 112          # 最小宽度：一列图标（左右内边距 + 一个格子）
MIN_H = 88           # 最小高度：标题栏 + 一点正文，允许压得很扁

# ---------------------------------------------------------------- 字体
FONT_REG = "C:/Windows/Fonts/msyh.ttc"
FONT_BOLD = "C:/Windows/Fonts/msyhbd.ttc"
FONT_LIGHT = "C:/Windows/Fonts/msyhl.ttc"
FONT_INDEX = 1      # msyh.ttc 里第 2 个 face 是 "Microsoft YaHei UI"（小字号更清爽）
FONT_UI = "C:/Windows/Fonts/segoeui.ttf"
FONT_SYM = "C:/Windows/Fonts/seguisym.ttf"

FS_TITLE = 14
FS_COUNT = 12
FS_ITEM = 13
FS_MENU = 13
FS_HINT = 12

# ---------------------------------------------------------------- 文本色
TEXT_TITLE = (246, 250, 254, 255)
TEXT_COUNT = (176, 185, 198, 255)
TEXT_ITEM = (214, 220, 230, 255)
TEXT_ITEM_HOT = (248, 250, 253, 255)
TEXT_FAINT = (140, 149, 162, 255)
TEXT_ACCENT = (146, 186, 255, 255)
TEXT_DANGER = (240, 124, 118, 255)

SEL_BG = (255, 255, 255, 18)
HOVER_BG = (255, 255, 255, 15)
SEP = (255, 255, 255, 14)

# ---------------------------------------------------------------- 预设
PRESETS = {
    "slate": {
        "name": "石墨",
        "top": (35, 39, 46),
        "bottom": (25, 28, 34),
        "border": (78, 86, 99),
        "accent": (110, 156, 255),
    },
    "ocean": {
        "name": "深海",
        "top": (26, 41, 58),
        "bottom": (18, 29, 42),
        "border": (60, 96, 134),
        "accent": (88, 178, 255),
    },
    "forest": {
        "name": "苔原",
        "top": (28, 45, 37),
        "bottom": (20, 33, 27),
        "border": (58, 98, 80),
        "accent": (92, 210, 152),
    },
    "amber": {
        "name": "琥珀",
        "top": (48, 38, 27),
        "bottom": (36, 28, 20),
        "border": (112, 86, 54),
        "accent": (248, 182, 88),
    },
    "rose": {
        "name": "玫红",
        "top": (49, 31, 39),
        "bottom": (36, 22, 30),
        "border": (114, 68, 84),
        "accent": (255, 140, 168),
    },
    "violet": {
        "name": "紫罗兰",
        "top": (41, 33, 57),
        "bottom": (30, 24, 43),
        "border": (90, 76, 128),
        "accent": (172, 142, 255),
    },
}
PRESET_KEYS = list(PRESETS.keys())

# 透明度档位：卡片主体的不透明度（1.0 = 不透明）
# 透明度档位：卡片主体的不透明度（1.0 = 不透明）
# 通透档从 0.55 提到 0.62：再低就把文字对比度压到看不清了（实测白壁纸下 0.55 只有 2.4:1）
OPACITY_LEVELS = [
    ("不透明", 1.0),
    ("半透明", 0.75),
    ("通透", 0.62),
]


def opacity_name(alpha: float) -> str:
    best = min(OPACITY_LEVELS, key=lambda kv: abs(kv[1] - alpha))
    return best[0]


def preset(key: str) -> dict:
    return PRESETS.get(key, PRESETS["slate"])


def mix(a, b, t: float):
    """按比例混合两个颜色（3 或 4 元组）。"""
    n = min(len(a), len(b))
    return tuple(int(round(a[i] * (1 - t) + b[i] * t)) for i in range(n))


def with_alpha(rgb, a: int):
    return (rgb[0], rgb[1], rgb[2], a)
