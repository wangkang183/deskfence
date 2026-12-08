"""在 DeskGo 二进制里找实现线索：用到的 API、拖放方式、壁纸处理、数据格式。"""
import os
import re
import sys

ROOT = r"D:\DeskGo"
PATTERNS = {
    "窗口/桌面层": [b"Progman", b"WorkerW", b"SHELLDLL_DefView", b"SetParent",
                b"GetShellWindow", b"HWND_BOTTOM", b"SetWindowPos"],
    "透明/合成": [b"UpdateLayeredWindow", b"SetLayeredWindowAttributes", b"WS_EX_LAYERED",
              b"DwmEnableBlurBehindWindow", b"DwmExtendFrameIntoClientArea",
              b"DwmSetWindowAttribute", b"WS_EX_NOREDIRECTIONBITMAP",
              b"DirectComposition", b"DComposition"],
    "拖动/拖放": [b"WM_DROPFILES", b"DragAcceptFiles", b"DragQueryFile", b"IDropTarget",
              b"RegisterDragDrop", b"DoDragDrop", b"OleInitialize"],
    "图标": [b"SHGetFileInfo", b"SHGetImageList", b"SHIL_", b"IImageList",
           b"ExtractIconEx", b"SHDefExtractIcon", b"IShellItemImageFactory",
           b"GetIconIndex", b"iconcache"],
    "文件夹监控": [b"SHChangeNotifyRegister", b"ReadDirectoryChangesW", b"FindFirstChangeNotification",
              b"IShellFolder", b"IFolderView", b"SHGetDesktopFolder", b"SHCreateItemFromParsingName"],
    "壁纸": [b"SystemParametersInfo", b"SPI_GETDESKWALLPAPER", b"TranscodedWallpaper",
           b"wallpaper", b"Wallpaper"],
    "数据/配置": [b".json", b".db", b".dat", b".cfg", b".ini", b"sqlite", b"SQLite"],
}

hits: dict[str, dict[str, list[str]]] = {k: {} for k in PATTERNS}
scanned = 0
for dirpath, dirnames, filenames in os.walk(ROOT):
    for fn in filenames:
        if not fn.lower().endswith((".exe", ".dll", ".sys")):
            continue
        path = os.path.join(dirpath, fn)
        try:
            if os.path.getsize(path) > 80 * 1024 * 1024:
                continue
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            continue
        scanned += 1
        for cat, pats in PATTERNS.items():
            for pat in pats:
                if pat in data:
                    hits[cat].setdefault(pat.decode("latin-1"), []).append(
                        os.path.relpath(path, ROOT))

print(f"扫描 {scanned} 个二进制\n")
for cat, found in hits.items():
    print(f"== {cat} ==")
    if not found:
        print("   （无）")
    for name, files in found.items():
        uniq = sorted(set(files))
        print(f"   {name:<34} {len(uniq)} 个文件，如 {uniq[0]}")
    print()
