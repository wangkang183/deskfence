# 桌格 DeskFence

一个 Windows 桌面整理小工具：把桌面上的文件和文件夹按规则收进「格子」面板里，桌面只留一块块整齐的卡片。

![效果预览](screenshots/hero.png)

> 上图是用真实文件图标 + 真实渲染器生成的渲染预览（背景为模拟桌面），不是截屏。

纯 Python + ctypes 手写 Win32，不依赖 PyQt / Electron / .NET；打包后是一个 32 MB 的绿色包，解压即用。

---

## 下载

- **成品包**：在 [Releases](../../releases/latest) 里下载 `DeskFence-1.0-win64.zip`，解压到任意目录，双击 `桌格.exe`
- **源码运行**：需要 Python 3.11+，见下面的「快速开始」

首次运行 Windows 可能弹「已保护你的电脑」——程序没有代码签名，点「更多信息 → 仍要运行」即可。

---

## 快速开始

```
双击「启动桌格.bat」
```

或者：

```
python main.pyw          # 带控制台，方便看报错
pythonw main.pyw         # 无控制台
python main.pyw --topmost   # 开发用：格子强制置顶，方便调界面
```

首次启动会自动扫描桌面，按类型把文件分配进四个格子（我的文件夹 / 文档 / 快捷方式 / 中转站），
并沿屏幕底部排成一行。布局、配色、归属关系都存在 `data/state.json`，下次启动原样恢复。

想退出：格子标题栏右键 →「退出桌格」，或托盘图标右键 →「退出」。

---

## 功能

**格子本身**

- 无边框圆角卡片，逐像素透明 + 柔和投影，深色玻璃质感，6 套配色
- **透明度三档**：不透明 / 半透明（默认）/ 通透，格子右键或托盘菜单一键切换；半透明时投影只画在卡片外侧，
  文字自动加深色投影，换亮壁纸也不糊
- 拖动标题栏移动；**四边四角**拖动调整大小（右/左/下 + 右下/左下），
  热区 12px、角落 26px，且允许从卡片外 6px 抓；
  光标实时变成双向箭头并在那条边上亮一条强调色细线（`WM_SETCURSOR` + `WM_MOUSELEAVE`）
- 尺寸**实时吸附**到整列/整行（容差 8px，看得见、可以拖过去），松手不再二次吸附，
  所以任何尺寸都能留住（例如 444px）
- 双击边缘 = 按内容自动贴合（列数取最接近当前宽度，行数刚好放下）
- 最小尺寸 112×88（一列、压扁也能用）
- **对齐**：拖动时实时吸附（工作区边缘、其它格子的边缘与**中线**，10px 容差），
  吸附瞬间弹出浅蓝**对齐参考线**（竖线/横线），松手消失
- **一键整齐排布**：标题栏右键 →「全部格子整齐排布」，按行折行、等间距、左上对齐
- 双击标题栏折叠 / 展开（带缓动动画）
- 标题栏右键：新建格子、重命名、**配色/透明度（点开直接选，带色块预览和勾选）**、按规则整理、新建文件夹、整齐排布、刷新、隐藏全部、退出、删除
- 细节：悬停图标上浮 1px、选中项描边强调色、滚动条悬停才出现、
  空格子显示虚线框和"把文件拖进来"、提示条带强调色圆点
- 文字用 **Microsoft YaHei UI**（msyh.ttc 第 2 个 face，小字号更清爽），按**墨迹框**做垂直居中；
  取消硬投影（1px 斜投影会把 13px 小字糊成一团）
- 折叠箭头是圆头折线，随折叠进度**旋转**（0°→180°），不是突然跳
- 滚轮滚动，条目多时右侧出现细滚动条
- 位置、大小、配色、透明度、折叠状态全部持久化：**松手即写盘**（不走 0.5s 防抖），
  并处理 `WM_QUERYENDSESSION / WM_ENDSESSION`，关机、注销、强杀都不丢最后一次摆放
- 启动只做"救回来"的校正：格子完全跑到屏幕外才拉回，靠边/靠下摆放的不会被挪走

**文件**

- 双击打开文件 / 进入文件夹，右键菜单：打开、**复制**、打开所在位置、重命名、属性、从格子移除、删除到回收站（带确认）
- **复制/粘贴**：右键条目「复制」把文件放进系统剪贴板（`CF_HDROP`），之后可以在资源管理器里 Ctrl+V；
  右键格子空白处「粘贴到此格」把剪贴板里的文件复制到桌面并归入该格子，同名自动加 ` - 副本`
- 格子内拖拽可跨格子移动归属，同一格子里拖拽可重新排序；拖出所有格子 = 移出（文件仍在桌面）
- 从资源管理器 / 桌面把文件或程序拖进格子（`WS_EX_ACCEPTFILES` → `WM_DROPFILES`，
  和腾讯桌面整理同一条路径；拖进来的外部程序/快捷方式不会被桌面同步清掉）
- 支持多选（Ctrl + 点击），可整批移动 / 打开
- 图标取自系统图标列表：优先用原生 48px 层（`SHIL_EXTRALARGE`）原样显示，不做缩放；
  只有该层缺失才退到 256px 层。快捷方式带箭头角标，取不到图标时退化成字母贴片
  （注意：把 256px 层缩到 48px 反而更糊——很多类型根本没有 256 原图，系统是拉伸填充的）

**同步**

- 每 2.5 秒扫一遍桌面（含公共桌面），新文件按规则自动进格子，删除的文件自动移出
- 「按规则整理此格」可以立刻按扩展名把桌面文件拉进当前格子
- 规则：文件夹 / 文档 / 图片 / 压缩包 / 快捷方式 / 音视频 / 代码 / 程序 / 其它

**其它**

- 托盘常驻：显示/隐藏格子、新建格子、自动整理开关、立即同步、隐藏系统桌面图标、开机自启、退出
- 开机自启写 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 的 `DeskFence` 项，
  命令是带引号的 exe 完整路径；程序被挪过目录时启动会自动修正（`heal_autostart`）
- 开机时可能比资源管理器先起来（`DefView` 还没建好）：接管桌面失败会每 1.5s 重试，最多 16 次
- 单实例保护：再点一次快捷方式会**唤醒已在运行的实例**（`WM_APP_ACTIVATE`）——
  必要时显示格子、弹提示、把卡片不透明地浮到最前 2.4 秒再回落；`--allow-multi` 可绕过

---

## 实现要点

| 能力 | 做法 |
| --- | --- |
| 卡片外观 | 原生 `WS_EX_LAYERED` 窗口 + `UpdateLayeredWindow`，整卡片由 PIL 渲染成 RGBA 后贴屏，所以圆角、投影、渐变都是真透明，不是色键抠图 |
| 拖动不闪 | 三个坑都要踩过去才不闪：①位移必须用**屏幕坐标**算（客户区坐标里含「窗口自己已经移动的量」，拿它算增量会和位移互相抵消，表现为来回抖）②移动用 `UpdateLayeredWindow` 连位置原子提交，不走 `SetWindowPos` ③鼠标消息可达 200-500Hz，位移按 16ms 帧节拍合并提交；另外 `WM_PAINT` 一律 `BeginPaint/EndPaint` 验证更新区，否则系统会反复合成 |
| 桌面层级 | 窗口 `HWND_BOTTOM` + `WS_EX_NOACTIVATE` + `WS_EX_TOOLWINDOW`：压在壁纸之上、普通窗口之下，点击不抢焦点 |
| 图标 | `SHGetFileInfo` 拿系统图标索引 → `SHGetImageList(SHIL_JUMBO)` 取 256px 图标 → LANCZOS 缩到 44px |
| 外部拖放 | `WS_EX_ACCEPTFILES` + `DragAcceptFiles`，由 Windows 发 `WM_DROPFILES`（HDROP），
和 DeskGo 同一条路径；不用 OLE `IDropTarget`，省掉 COM 托管和 STA 的一堆坑 |
| 接管桌面 | 用 shell 自己的「显示桌面图标」命令（`WM_COMMAND 0x7402`）关掉图标，**DefView 保持可见**：
桌面右键菜单、往桌面拖文件都正常；退出时按「启动前状态」还原 |
| 隐藏图标的坑 | 早期版本直接 `ShowWindow(DefView, SW_HIDE)`，结果桌面右键菜单一起没了（菜单是 DefView 提供的）。
现在只在 `HideIcons` 层面动手，并且启动时 `ensure_defview_visible()` 修掉老版本留下的状态 |
| 拖拽取哪些条目 | 有 Ctrl 多选就整批，否则取按下的那一个（`_drag_paths`）。
早期版本取 `selected`，在"单击不再选中"之后拖拽会拿到空列表，表现为"拖不动"——这个坑踩过一次 |
| 半透明叠加 | 必须画到独立图层再 `alpha_composite`。PIL 的 `ImageDraw` 在 RGBA 图上画半透明色是**替换** alpha 而不是混合，
直接用会让那块比卡片还透明（看起来像发白的斑）——胶囊、悬停底色、选中底色、标签暗色带都踩过这个坑 |
| 消息循环 | 窗口消息由 Tk 的 mainloop 统一泵；所有在消息回调里要做的界面动作都投递到主循环执行，避免 Tk 重入崩溃 |
| 菜单 | 自绘分层窗口菜单（不是原生菜单），支持悬停高亮、勾选、禁用、危险项 |
| 托盘 | 独立线程跑消息循环 + `Shell_NotifyIcon` + 原生 `TrackPopupMenu` |

代码结构：

```
app/winapi.py    Win32 封装（分层窗口、Shell 操作、桌面图标开关、WM_DROPFILES、开机自启）
app/render.py    PIL 渲染（卡片、菜单、拖拽幽灵、提示条）
app/icons.py     系统图标提取 + 缓存
app/fence.py     格子窗口与全部鼠标交互
app/menu.py      自绘弹出菜单
app/dialogs.py   Tk 对话框（输入/确认/选择/提示条）
app/tray.py      托盘图标与菜单
app/model.py     数据模型与 JSON 持久化
app/scan.py      桌面扫描
app/app.py       主控：状态、同步、动作分发
```

依赖：Python 3.11+、Pillow、numpy，以及 Windows 自带组件；不依赖 pywin32（全 ctypes）。字体用系统自带的微软雅黑。

---

## 数据与配置

`data/state.json`：

```json
{
  "options": {"auto_classify": true, "card_alpha": 0.75, "snap": true,
              "sync_seconds": 2.5, "fit_on_first_run": false},
  "fences": [
    {"id": "4c2d834d", "title": "文档", "x": 386, "y": 864, "w": 336, "h": 512,
     "preset": "ocean", "rule": "docs", "collapsed": false,
     "items": ["C:\\Users\\you\\Desktop\\需求.md"]}
  ],
  "ignored": ["C:\\Users\\you\\Desktop\\不想收的文件.txt"]
}
```

- `card_alpha` 是卡片主体不透明度：`1.0` 不透明 / `0.75` 半透明 / `0.55` 通透，也可以直接写任意 0~1 的数值

- `items` 是文件绝对路径，格子只是「引用」，不移动也不复制桌面文件
- `ignored` 是手动移出过的路径，自动整理会跳过它们
- 想彻底重来：删掉 `data/state.json` 再启动（**只是重装/升级程序不会清数据**；
  状态文件读坏时会另存 `state.json.corrupt` 再从默认布局起步，不悄悄覆盖）

`data/error.log` 记录启动期的致命异常（`pythonw` 模式没有控制台，看这里）。

---

## 已知限制

- **默认接管桌面**：启动时收起系统桌面图标层（`SHELLDLL_DefView`），桌面只显示格子，
避免同一个文件在桌面和格子里各出现一次；退出时还原成启动前的状态。
想回到「共存」就在格子/托盘右键里关掉「隐藏系统桌面图标」。
  如果还开着腾讯桌面整理之类的工具，它自己的格子仍会画在桌面上——那是它的窗口，需要单独关掉。
- 不支持多显示器独立摆放（格子可以拖到副屏，但吸附和"底部对齐"只按主屏工作区算）。
- 目前按 100% / 系统 DPI 缩放做了一版适配，混合 DPI 多屏下细节可能不完美。
- 没有快捷键（格子用 `WS_EX_NOACTIVATE`，不抢键盘焦点是有意的）。
- 文件只在「出现/消失」两种情况下同步；重命名会被当成删一个加一个（手动调整过的归属会回到规则默认）。

---

## 参考实现：腾讯桌面整理（DeskGo 4.3.1832.127）是怎么做的

用 `tools/spy_*.py` 在本机实测（进程 `DesktopMgr64.exe`，`D:\DeskGo\`），结论：

| 维度 | DeskGo 的做法 | 我怎么做的 |
| --- | --- | --- |
| 窗口结构 | **单个全屏非分层窗口** `TXMiniSkin`（2560×1439，`WS_POPUP\|VISIBLE\|CLIPSIBLINGS\|CLIPCHILDREN`，`WS_EX_TOOLWINDOW\|ACCEPTFILES`，无窗口区域） | 每个格子一个 `WS_EX_LAYERED` 窗口 |
| 桌面层级 | 就压在 `SHELLDLL_DefView`（桌面图标层）**正上方**、普通窗口之下（实测 z 序 `next` 就是 DefView） | `HWND_BOTTOM`，实测同样位于 Progman（含 DefView）之上、普通窗口之下 |
| 别处为什么透明 | **不是透明**：窗口自己画壁纸。`PrintWindow` 抓它的内容，空白处就是壁纸色；二进制里有 `SPI_GETDESKWALLPAPER`（`Features.dll`） | 真逐像素 alpha（`UpdateLayeredWindow`），所以圆角和投影是真实的，不需要自己画壁纸 |
| 拖动为什么不闪 | 拖动是**窗口内部的矩形重绘**，全程不移动任何窗口 | 移动窗口内容表面；靠「按帧合并提交」把提交频率压到刷新率 |
| 拖放 | 主窗口带 `WS_EX_ACCEPTFILES`，靠 `WM_DROPFILES` 收文件（DeskGo 也是这个路子） | 同样用 `WS_EX_ACCEPTFILES` + `WM_DROPFILES`（一致） |
| 图标 | `SHGetImageList` + `SHGetFileInfo`（`Features.dll`） | 同样用系统图标列表，优先 48px 原生层 |
| 变化监听 | `ReadDirectoryChangesW` / `FindFirstChangeNotification` + `IShellFolder` | 2.5 秒轮询（更简单，后续可换） |
| 数据 | SQLite + JSON + ini | JSON（`data/state.json`） |

**取舍**：DeskGo 的单窗口 + 自绘壁纸是「接管桌面」的路子，代价是要自己维护壁纸位图、且和真实桌面图标层争夺绘制权；
本项目的共存定位需要真透明，所以保留「每格子一个分层窗口」，只把它的**拖动策略**学过来——按帧提交、
不逐条响应鼠标消息。实测在 333Hz 输入下逐帧内容匹配率从 0.70 提升到 1.00。

---

## 打包与安装

已打包好的成品（本机）：

- 安装位置：`%LOCALAPPDATA%\Programs\DeskFence\桌格.exe`
- 桌面 / 开始菜单快捷方式：`桌格`
- 便携压缩包：`personawork\桌格-1.0-win64.zip`（32 MB，解压即用，可整个文件夹拷走）

重新打包：

```bash
python tools/make_icon.py                 # 生成 tools/icon.ico
python -m PyInstaller --noconfirm --onedir --windowed --name DeskFence \
    --icon tools/icon.ico --version-file build/version.txt \
    --exclude-module test --distpath dist --workpath build/pyi main.pyw
# 产物：dist/DeskFence/DeskFence.exe + _internal/（约 71 MB）
```

打包踩过的三个坑（都已在代码里处理）：

1. **模块名 `win` 是非法名**：PyInstaller 分析阶段会报 `invalid module named app.win`，
   于是所有 `from . import win` 都会在运行时 `ImportError`。模块已改名 `app/winapi.py`。
2. **单文件模式（`--onefile`）在这台机器上起不来**：bootloader 报
   `Could not create temporary directory!`（换干净 TEMP 也一样），所以用 `--onedir`。
   顺带好处是启动快——实测 0.67s 出第一个格子、0.87s 四个就绪。
3. **放在「下载」目录里会被降权运行**：未签名 exe 从下载目录启动时进程是 Low 完整性，
   `Shell_NotifyIcon` 直接 `err=5 ACCESS_DENIED`（托盘没了）。装到
   `%LOCALAPPDATA%\Programs\` 下就是 Medium，托盘正常。代码里对这种情况做了兜底：
   启动日志记录完整性/托盘状态，托盘失败时弹提示，并把关键开关也放进格子右键菜单。

运行期日志（用户报障时让 ta 直接发这两个文件）：

- `data\app.log`：每次启动的 `frozen / integrity / tray / data / fences`
- `data\error.log`：启动异常栈

卸载：删掉 `%LOCALAPPDATA%\Programs\DeskFence` 和两个快捷方式即可（程序不写注册表，
只有「开机自启」会写 `HKCU\...\Run`，在托盘/右键菜单里关掉即可）。

---

## UI 检核（ui-design-system 的 Audit Protocol）

用 `tools/audit_ux.py` 做可测量的检核（对比度按 WCAG、点击目标按指针/触摸两类下限、间距看 4pt 网格、字号看层级数量）：

| 维度 | 改进前 | 改进后 |
| --- | --- | --- |
| 半透明 × 白壁纸：条目标签 | 4.69:1 | **6.36:1** |
| 半透明 × 白壁纸：标题 | 6.45:1 | **7.15:1** |
| 通透 × 白壁纸：条目标签 | 2.40:1（不可读） | **4.71:1** |
| 通透 × 白壁纸：标题 | 3.30:1 | **4.58:1** |
| 折叠箭头 / 更多按钮 点击区 | 34×38 / 30×38 | **40×40 / 32×40** |
| 缩放边缘 | 5px | **10px** |
| 间距 4pt 网格 | 8 项不在网格 | **全部对齐** |
| 字号层级 | 4 级（11/12/13/15） | **3 级（12/13/16）** |
| 交互状态 | 缺按下态 | **悬停/选中/按下/禁用齐全** |

关键改动：
- 半透明时整体压暗卡片（`darken = 1 - 0.35*(1-alpha)`），并在文件标签下铺一层随透明度增强的暗色带
  （`scrim = 120*(1-alpha)`），保证换亮壁纸也读得清；
- 计数胶囊在低透明度时切成深色底；通透档从 0.55 收到 0.62（再低文字就救不回来了）；
- 条目字号 12→13、标题 15→16、提示 11→12，层级收敛到 3 级；
- 所有尺寸对齐 4pt 网格（TITLE_H 40、PAD_X 12、CELL 88×96、菜单行 36）；
- 补了按下态：条目按下底色加深 + 图标下压 1px，标题栏折叠/更多按钮同样有按下反馈。

**刻意保留的不一致**：托盘菜单用的是系统原生菜单（不是自绘深色菜单）——托盘属于系统表面，
跟随系统主题更符合平台预期，和 macOS 状态菜单一个道理。

---

## 开发辅助脚本

`tools/` 下都是自检脚本，用不到可以删：

| 脚本 | 用途 |
| --- | --- |
| `preview_render.py` | 离线渲染卡片/菜单/提示条到 PNG，改样式不用反复开窗口 |
| `make_hero.py` | 生成 README 里的效果预览图 |
| `test_dropfiles.py` | 往格子发一条真实 `WM_DROPFILES`（造 HDROP），验证外部拖放落地与持久化 |
| `test_attach_external.py` | 集成测试：外部程序加入后多轮同步仍在、删除的文件会被移除、移除会落到中转站 |
| `test_arrange.py` | 集成测试：整齐排布的等间距/不出屏、边缘与中线吸附、远离不吸附 |
| `test_resize.py` | 集成测试：四边四角一次命中、自由尺寸不被吸走、左边拖动锚点正确、双击贴合、最小尺寸 |
| `live_resize.py` | 对运行中的实例发真实鼠标消息拖右边缘，验证窗口真的变宽（松手不回弹） |
| `test_guides.py` | 合成拖动验证对齐参考线出现/松手消失，并截图 |
| `audit_ux.py` | UX 检核：WCAG 对比度（含半透明叠不同壁纸）、点击目标、4pt 网格、字号层级、状态覆盖 |
| `sim_drag.py` | 用 `SendInput` 发一条真实鼠标拖拽（按下→移动→抬起），验证需要真实输入的功能 |
| `min_restore.py` | 最小化/还原其它窗口，方便在干净桌面上做交互验证 |
| `test_layout.py` | 网格布局与命中测试单测：列数、滚动钳制、坐标→条目、文本折行 |
| `cmp_icon_quality.py` | 对比 48px 层 / 256px 层图标清晰度（排查"图标糊"用） |
| `dbg_icon_pick.py` | 打印某个文件最终选了哪一层图标 |
| `record_drag.py` | 录屏式拖动测量：后台连续抓帧 + 真实鼠标拖动，逐帧比对「窗口矩形内是否还是卡片」，用来抓抖动/滞后。可传 `区域 秒数 帧率 按下点` |
| `test_drag_flicker.py` | 合成鼠标消息版拖动测量（不依赖真实鼠标）：逐帧抓屏算内容匹配率。设 `DESKFENCE_LEGACY_DRAG=1` 启动可还原旧行为做 A/B |
| `spy_windows.py` / `spy_desktop_tree.py` | 扒某进程的窗口架构（含挂进桌面的子窗口）：类名、样式、父子关系、区域 |
| `spy_zorder.py` | 按 z 序列出桌面层窗口，看各家整理软件插在哪一层 |
| `spy_find_skin.py` | 全局搜 `TXMiniSkin` 之类特征窗口 |
| `spy_capture_deskmgr.py` | 抓桌面整理全屏层的内容，判断它是「自绘壁纸」还是「真透明」 |
| `spy_deskmgr_strings.py` | 扫 DeskGo 二进制里用到的 API（拖放/图标/壁纸/监听） |
| `test_autostart.py` | 开机自启注册表写入/读回/清理 |
| `sim_tray.py` | 向托盘窗口投递左/右键消息，验证托盘菜单 |
| `diag_windows.py` | 列出格子窗口的类名、可见性、位置、扩展样式 |
| `diag_tray.py` | 排查 `Shell_NotifyIcon` / `NOTIFYICONDATA` 结构问题 |
| `diag_capture.py` | `PrintWindow` 抓单个格子窗口内容（不受遮挡影响） |
| `probe_hit.py` | 屏幕上某点命中的窗口是谁 |
| `raise_windows.py` | 把格子窗口提到最上层（配合截图验证） |
| `inspect_state.py` | 打印当前 state.json 的格子与条目 |

> 注意：如果在受限环境（低完整性级别进程）里运行，Windows 会挡掉
> `Shell_NotifyIcon`（托盘）和 `HKCU` 写入（开机自启），此时这两项会静默失败并给出提示，
> 正常双击启动不受影响。托盘菜单用的是系统原生菜单，跟随系统主题。

---

## 许可

[MIT](LICENSE)。随便用、随便改，出了问题不负责。

## 致谢

界面的配色、圆角、阴影尺寸参考了腾讯桌面整理（DeskGo）和 Windows 11 的原生风格；
图标全部取自系统图标列表，不打包任何第三方素材。

