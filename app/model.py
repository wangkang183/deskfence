"""数据模型：格子、归属关系、选项，以及 JSON 持久化。"""
from __future__ import annotations

import json
import os
import sys
import time
import uuid
from dataclasses import dataclass, field

from . import winapi as W


def _app_root() -> str:
    """程序根目录：源码运行时是仓库目录，PyInstaller 打包后是 exe 所在目录。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _data_dir(root: str) -> str:
    """优先放在程序旁边（便携）；不可写时退到 %LOCALAPPDATA%\\DeskFence。"""
    preferred = os.path.join(root, "data")
    try:
        os.makedirs(preferred, exist_ok=True)
        probe = os.path.join(preferred, ".writable")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("1")
        os.remove(probe)
        return preferred
    except OSError:
        fallback = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
                                "DeskFence")
        os.makedirs(fallback, exist_ok=True)
        return fallback


ROOT = _app_root()
DATA_DIR = _data_dir(ROOT)
STATE_PATH = os.path.join(DATA_DIR, "state.json")

DOC_EXTS = {".doc", ".docx", ".pdf", ".txt", ".md", ".rtf", ".wps", ".xls", ".xlsx",
            ".csv", ".ppt", ".pptx", ".html", ".htm", ".xml", ".json", ".log", ".epub"}
IMG_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".psd", ".svg", ".ico",
            ".tif", ".tiff", ".heic", ".raw"}
ARC_EXTS = {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso", ".cab", ".001"}
LNK_EXTS = {".lnk", ".url"}
MEDIA_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".mp3", ".wav", ".flac",
              ".aac", ".m4a", ".ogg"}
CODE_EXTS = {".py", ".js", ".ts", ".java", ".c", ".cpp", ".h", ".cs", ".go", ".rs",
             ".sql", ".sh", ".bat", ".ps1", ".vue", ".css"}
EXE_EXTS = {".exe", ".msi", ".appx", ".jar"}

RULES = {
    "folders": "文件夹",
    "docs": "文档",
    "images": "图片",
    "archives": "压缩包",
    "shortcuts": "快捷方式",
    "media": "音视频",
    "code": "代码",
    "exe": "程序",
    "others": "其它",
    "all": "全部",
    "none": "手动",
}
RULE_KEYS = list(RULES.keys())


def match_rule(rule: str, path: str) -> bool:
    if rule == "all":
        return True
    if rule == "none":
        return False
    try:
        is_dir = os.path.isdir(path)
    except OSError:
        is_dir = False
    ext = os.path.splitext(path)[1].lower()
    if rule == "folders":
        return is_dir
    if is_dir:
        return False
    if rule == "shortcuts":
        return ext in LNK_EXTS
    if rule == "others":
        return not (ext in DOC_EXTS or ext in IMG_EXTS or ext in ARC_EXTS
                    or ext in LNK_EXTS or ext in MEDIA_EXTS or ext in CODE_EXTS
                    or ext in EXE_EXTS)
    if rule == "docs":
        return ext in DOC_EXTS
    if rule == "images":
        return ext in IMG_EXTS
    if rule == "archives":
        return ext in ARC_EXTS
    if rule == "media":
        return ext in MEDIA_EXTS
    if rule == "code":
        return ext in CODE_EXTS
    if rule == "exe":
        return ext in EXE_EXTS
    return False


DEFAULT_OPTIONS = {
    "auto_classify": True,
    "card_alpha": 0.75,   # 半透明
    "snap": True,
    "hidden": False,
    "sync_seconds": 2.5,
    "fit_on_first_run": True,
    # 接管桌面：把系统桌面图标层收起来，只留格子（否则同一个文件会显示两遍）
    "hide_desktop_icons": True,
}


@dataclass
class Fence:
    id: str
    title: str
    x: int = 60
    y: int = 60
    w: int = 340
    h: int = 360
    preset: str = "slate"
    rule: str = "none"
    collapsed: bool = False
    items: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id, "title": self.title, "x": self.x, "y": self.y,
            "w": self.w, "h": self.h, "preset": self.preset, "rule": self.rule,
            "collapsed": self.collapsed, "items": self.items,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Fence":
        return cls(
            id=str(d.get("id") or uuid.uuid4().hex[:8]),
            title=str(d.get("title", "新格子")),
            x=int(d.get("x", 60)), y=int(d.get("y", 60)),
            w=int(d.get("w", 340)), h=int(d.get("h", 360)),
            preset=str(d.get("preset", "slate")),
            rule=str(d.get("rule", "none")),
            collapsed=bool(d.get("collapsed", False)),
            items=[p for p in d.get("items", []) if isinstance(p, str)],
        )


class State:
    def __init__(self) -> None:
        self.fences: list[Fence] = []
        self.ignored: set[str] = set()
        self.options: dict = dict(DEFAULT_OPTIONS)
        self._dirty = False

    # ------------------------------------------------------------ 持久化
    @classmethod
    def load(cls) -> "State":
        st = cls()
        if not os.path.exists(STATE_PATH):
            st.seed_defaults()
            st.save()
            return st
        try:
            with open(STATE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            # 读坏了也别悄悄覆盖：留一份现场，再从默认布局开始
            try:
                os.replace(STATE_PATH, STATE_PATH + ".corrupt")
            except Exception:
                pass
            st.seed_defaults()
            return st
        st.fences = [Fence.from_dict(d) for d in data.get("fences", []) if isinstance(d, dict)]
        st.ignored = set(data.get("ignored", []))
        opts = data.get("options", {})
        if isinstance(opts, dict):
            st.options.update(opts)
        if not st.fences:
            st.seed_defaults()
        return st

    def save(self, force: bool = False) -> None:
        if not self._dirty and not force:
            return
        os.makedirs(DATA_DIR, exist_ok=True)
        data = {
            "version": 1,
            "options": self.options,
            "fences": [f.to_dict() for f in self.fences],
            "ignored": sorted(self.ignored),
            "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        tmp = STATE_PATH + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, STATE_PATH)
            self._dirty = False
        except Exception:
            pass

    def touch(self) -> None:
        self._dirty = True

    # ------------------------------------------------------------ 默认布局
    def seed_defaults(self) -> None:
        left, top, right, bottom = W.work_area()
        specs = [
            ("我的文件夹", "folders", "slate"),
            ("文档", "docs", "ocean"),
            ("快捷方式", "shortcuts", "violet"),
            ("中转站", "none", "amber"),
        ]
        w, h = 336, 372
        gap = 26
        # 从工作区右侧往左排，避开桌面左侧常见的图标/其它工具面板
        x = right - 56
        y = top + 56
        for title, rule, preset in reversed(specs):
            x -= w
            self.fences.insert(0, Fence(id=uuid.uuid4().hex[:8], title=title, x=max(left + 20, x),
                                        y=y, w=w, h=h, preset=preset, rule=rule))
            x -= gap

    # ------------------------------------------------------------ 查询
    def fence(self, fid: str) -> Fence | None:
        for f in self.fences:
            if f.id == fid:
                return f
        return None

    def fence_of(self, path: str) -> Fence | None:
        for f in self.fences:
            if path in f.items:
                return f
        return None

    def all_items(self) -> set[str]:
        out = set()
        for f in self.fences:
            out.update(f.items)
        return out

    def remove_item(self, path: str) -> Fence | None:
        for f in self.fences:
            if path in f.items:
                f.items.remove(path)
                self.touch()
                return f
        return None

    def add_item(self, fence: Fence, path: str, index: int = -1) -> bool:
        if path in fence.items:
            return False
        if index < 0 or index > len(fence.items):
            fence.items.append(path)
        else:
            fence.items.insert(index, path)
        self.ignored.discard(path)
        self.touch()
        return True

    def move_items(self, paths: list[str], target: Fence | None, index: int = -1) -> int:
        moved = 0
        for p in list(paths):
            for f in self.fences:
                if p in f.items:
                    f.items.remove(p)
            if target is None:
                self.ignored.add(p)
            elif p not in target.items:
                self.add_item(target, p, index if index >= 0 else -1)
                moved += 1
        self.touch()
        return moved

    def new_fence(self, title: str, x: int, y: int, w: int = 336, h: int = 340,
                  preset: str = "slate", rule: str = "none") -> Fence:
        f = Fence(id=uuid.uuid4().hex[:8], title=title, x=x, y=y, w=w, h=h,
                  preset=preset, rule=rule)
        self.fences.append(f)
        self.touch()
        return f

    def delete_fence(self, fid: str) -> Fence | None:
        for i, f in enumerate(self.fences):
            if f.id == fid:
                self.fences.pop(i)
                self.touch()
                return f
        return None
