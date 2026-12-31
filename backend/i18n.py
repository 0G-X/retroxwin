# -*- coding: utf-8 -*-
"""Backend localization helpers (zh / en)."""
import re
import threading

_local = threading.local()

PLATFORM_EN = {
    "nes": ("FC / NES", "Classic NES collection: featured, translated, hacked and Chinese RPG titles"),
    "snes": ("SFC / SNES", "The 16-bit golden age: SFC featured, translated and hacked titles"),
    "gba": ("GBA", "Game Boy Advance: translations, Top100 and hacks"),
    "gb": ("Game Boy", "Original Game Boy collections and hacks"),
    "gbc": ("Game Boy Color", "GBC Chinese titles and complete sets"),
    "n64": ("Nintendo 64", "Curated N64 collection including iQue Chinese titles"),
    "genesis": ("MD / Genesis", "Mega Drive / Genesis collections, featured titles and hacks"),
    "psx": ("PlayStation", "Curated PS1 discs, ready to play in PBP multi-disc format"),
    "nds": ("Nintendo DS", "Curated Chinese NDS titles with dual-screen rendering"),
    "psp": ("PSP", "Curated PSP titles in CSO / ISO format"),
    "dreamcast": ("Dreamcast", "Dreamcast classics in CDI and CHD images"),
    "saturn": ("Sega Saturn", "Curated Chinese Sega Saturn titles in CHD format"),
    "segacd": ("Sega CD", "Mega-CD / Sega CD disc games"),
    "pcengine": ("PC Engine", "PC Engine / TurboGrafx-16 collections"),
    "pcenginecd": ("PC Engine CD", "PC Engine CD disc games"),
    "wonderswan": ("WonderSwan", "Curated Bandai WonderSwan titles"),
    "wonderswancolor": ("WonderSwan Color", "Curated WonderSwan Color titles"),
    "ngp": ("Neo Geo Pocket", "Curated Neo Geo Pocket titles"),
    "ngpc": ("Neo Geo Pocket Color", "Curated Neo Geo Pocket Color titles"),
    "virtualboy": ("Virtual Boy", "Nintendo Virtual Boy red stereo handheld"),
    "cps1": ("CPS1 Arcade", "Capcom Play System 1 arcade collection"),
    "cps2": ("CPS2 Arcade", "Capcom Play System 2 arcade collection"),
    "cps3": ("CPS3 Arcade", "Capcom Play System 3 arcade collection"),
    "neogeo": ("Neo Geo", "SNK Neo Geo AES / MVS arcade collection"),
    "fbneo": ("FB Neo Arcade", "Large FinalBurn Neo arcade collection"),
    "mame": ("MAME Arcade", "Classic MAME arcade collection"),
    "pgm": ("PGM Arcade", "IGS PolyGame Master arcade collection"),
    "naomi": ("NAOMI Arcade", "SEGA NAOMI arcade board powered by Flycast"),
    "gamegear": ("Game Gear", "Curated SEGA Game Gear titles"),
    "mastersystem": ("Master System", "Classic SEGA Master System collection"),
    "atari2600": ("Atari 2600", "Classic Atari 2600 games"),
    "atari7800": ("Atari 7800", "Atari 7800 classic collection"),
    "atarilynx": ("Atari Lynx", "Atari Lynx color handheld"),
    "gameandwatch": ("Game & Watch", "Game & Watch handheld LCD games"),
    "msx": ("MSX", "Classic MSX / MSX2 collection"),
    "pc98": ("PC-98", "NEC PC-98 classic games (experimental)"),
    "dos": ("DOS Games", "Classic DOS PC games running on the DOSBox Pure core"),
    "windows": ("Windows Games", "Local native Windows games (.exe / .lnk / .bat) launched directly"),
    "steam": ("Steam Games", "Automatically detected installed Steam games launched via the Steam client"),
    "stream": ("Streaming", "Streaming game entries such as Moonlight, Steam Link and Parsec with custom launch commands"),
}

CORE_DESC_EN = {
    "fceumm": "FC / NES core with excellent compatibility for translations, hacks and multicart ROMs",
    "snes9x": "SFC / SNES core: fast, highly compatible and supports special chips",
    "gambatte": "Accurate GB / GBC core with save states and color correction",
    "mgba": "GBA core with support for translations, hacks and real-time clock",
    "genesis_plus_gx": "All-in-one core for MD / Genesis, Sega CD, SMS and Game Gear",
    "mupen64plus_next": "N64 core with high-resolution rendering and rumble support",
    "pcsx_rearmed": "PS1 core with native PBP multi-disc support and high performance",
    "mednafen_psx_hw": "High-accuracy hardware-rendered PS1 core (alternative)",
    "flycast": "Dreamcast / NAOMI core supporting CDI, CHD and ZIP images",
    "fbneo": "Arcade core covering CPS1/2/3, Neo Geo, PGM and FB Neo sets",
    "melonds": "NDS core with dual-screen rendering, touch and microphone support",
    "ppsspp": "PSP core supporting CSO / ISO images and high-resolution rendering",
    "mednafen_saturn": "High-accuracy Sega Saturn core supporting CHD images",
    "stella": "Atari 2600 core",
    "prosystem": "Atari 7800 core",
    "handy": "Atari Lynx core",
    "mednafen_pce": "High-accuracy PC Engine / PC Engine CD core",
    "mednafen_ngp": "Neo Geo Pocket / Color core",
    "mednafen_vb": "Virtual Boy core",
    "mednafen_wswan": "WonderSwan / WonderSwan Color core",
    "fmsx": "MSX / MSX2 core using MSX BIOS",
    "bluemsx": "Alternative MSX core",
    "gw": "Game & Watch core supporting .mgw games",
    "mame2003_plus": "Classic MAME core for 0.78 arcade ROM sets",
    "mame2010": "MAME 2010 core as an alternative for MAME sets",
    "np2kai": "PC-98 core (experimental)",
    "dosbox_pure": "DOS game core with built-in DOSBox for classic DOS games",
    "desmume2015": "Alternative NDS core",
}

COLLECTION_EN = {
    "精选": "Featured", "精选合集": "Featured", "中文": "Chinese", "汉化": "Translated",
    "原版精选": "Original Featured", "原版": "Original", "候选": "Alternative",
    "改版": "Hacks", "改版合集": "Hacks", "全集": "Complete", "分类合集": "Category",
    "中文 RPG": "Chinese RPG", "光盘精选": "Disc Featured", "街机精选": "Arcade Featured",
    "本地程序": "Local Apps", "Steam 库": "Steam Library", "串流入口": "Streaming",
}

GENRE_EN = {
    "角色扮演": "RPG", "动作角色扮演": "Action RPG", "动作冒险": "Action Adventure",
    "动作": "Action", "冒险": "Adventure", "射击": "Shooter", "格斗": "Fighting",
    "策略": "Strategy", "模拟": "Simulation", "体育": "Sports", "竞速": "Racing",
    "益智": "Puzzle", "休闲": "Casual", "恐怖": "Horror", "生存恐怖": "Survival Horror",
    "战术谍报动作": "Tactical Espionage Action", "角色扮演游戏": "RPG", "战略": "Strategy",
    "战棋": "Tactical RPG", "音乐": "Music", "桌牌": "Board & Card", "养成": "Raising Sim",
}

EXTERNAL_LABELS_EN = {
    "Windows 原生程序": "Native Windows app", "Steam 客户端": "Steam client", "串流启动": "Streaming launcher",
}

_NAME_MAP = None
_DESC_MAP = None


def _ensure_maps():
    global _NAME_MAP, _DESC_MAP
    if _NAME_MAP is not None:
        return
    from catalog import PLATFORMS, CORE_INFO
    names, descs = {}, {}
    for p in PLATFORMS:
        en = PLATFORM_EN.get(p["id"])
        if en:
            names[p["name"]] = en[0]
            descs[p["desc"]] = en[1]
    for cid, info in CORE_INFO.items():
        if cid in CORE_DESC_EN:
            descs[info["desc"]] = CORE_DESC_EN[cid]
    _NAME_MAP, _DESC_MAP = names, descs

# Exact-message translations
_EXACT = {
    # scanner / scan state
    "准备扫描…": "Preparing scan…",
    "扫描完成": "Scan complete",
    "扫描失败": "Scan failed",
    "扫描已在进行中": "A scan is already running",
    "ROM 目录不存在，请在设置中指定正确的 ROM 根目录": "ROM directory does not exist. Please set a valid ROM root in Settings.",
    "准备 BIOS 与路径索引": "Preparing BIOS and path index",
    "解析 gamelist 元数据": "Parsing gamelist metadata",
    "扫描 ROM 文件": "Scanning ROM files",
    "分析 ROM 内容指纹": "Hashing ROM content",
    "整理游戏资料与封面": "Indexing metadata and covers",
    "写入游戏库": "Writing library database",
    "同步 Windows / Steam / 串流游戏": "Syncing Windows / Steam / streaming games",
    # server
    "PC-98 为实验性支持，部分游戏可能无法正常运行": "PC-98 support is experimental; some games may not run properly",
    "NAOMI 街机需要 BIOS 与配套 CHD，首次加载可能较慢": "NAOMI arcade requires BIOS and matching CHD files; first load may take a while",
    "游戏不存在": "Game not found",
    "ROM 根目录不存在，请检查路径": "ROM root directory does not exist. Please check the path.",
    "ROM 目录列表格式不正确": "Invalid ROM folder list format",
    "请至少添加一个有效的 ROM 目录": "Please add at least one valid ROM folder",
    "Steam 安装目录不存在，请检查路径": "Steam directory does not exist. Please check the path.",
    "文件或目录不存在": "File or directory does not exist",
    "目录不存在": "Directory does not exist",
    "不支持的添加类型": "Unsupported type",
    "无效的游戏编号": "Invalid game ID",
    "未知接口": "Unknown API endpoint",
    "请填写游戏名称": "Please enter a game name",
    "游戏名称过长": "Game name is too long",
    "该平台尚未配置模拟核心": "No emulator core configured for this platform",
    # launcher
    "无法连接下载服务器": "Cannot connect to download server",
    "下载超时": "Download timed out",
    "下载数据不完整": "Download incomplete",
    "未知核心": "Unknown core",
    "压缩包内容异常": "Unexpected archive content",
    "压缩包校验失败": "Archive verification failed",
    "下载失败，请检查网络后重试": "Download failed. Check your network and try again.",
    "尚未设置 ROM 目录": "ROM directory is not configured",
    "ROM 文件不存在，可能已被移动或删除": "ROM file not found; it may have been moved or deleted",
    "已有游戏正在运行，请先结束当前游戏": "A game is already running. Stop it first.",
    "RetroArch 运行时缺失，请重新安装或恢复 runtime/retroarch": "RetroArch runtime is missing. Reinstall or restore runtime/retroarch.",
    "该条目缺少 Steam AppID": "This entry has no Steam AppID",
    "未检测到 Steam 客户端，请先安装 Steam，或在「设置 → Steam 游戏」中指定 Steam 安装目录": "Steam client not found. Install Steam or set the Steam directory in Settings → Steam Games.",
    "未找到该 Steam 游戏的安装目录，请确认游戏已完整安装，然后重新扫描游戏库": "Steam game install folder not found. Make sure the game is fully installed, then rescan the library.",
    "未配置串流启动命令": "No streaming launch command configured",
    "未能检测到 Steam 游戏进程。请确认 Steam 已登录，并且该游戏可以正常启动。": "Steam game process was not detected. Make sure Steam is signed in and the game can start.",
    "模拟器意外退出": "Emulator exited unexpectedly",
    "模拟核心无法加载该 ROM": "The emulator core could not load this ROM",
    "模拟核心未能加载游戏内容": "The emulator core failed to load the game content",
    "模拟核心加载失败": "Emulator core failed to load",
    "加载失败": "Load failed",
    "无法从压缩包中读取 ROM 文件": "Cannot read ROM file from archive",
    "当前没有运行中的游戏": "No game is currently running",
    "未配置启动程序": "no launch program configured",
    # external
    "路径不存在，请检查后重试": "Path does not exist. Check it and try again.",
    "该文件夹中没有找到可执行的游戏程序": "No executable game program found in this folder",
    "无法解析该快捷方式的目标程序": "Cannot resolve the shortcut target",
    "仅支持 .exe / .lnk / .bat / .cmd 程序": "Only .exe / .lnk / .bat / .cmd programs are supported",
    "请填写串流游戏名称": "Please enter a streaming game name",
    "请填写启动程序或串流 URL": "Please enter a launch program or streaming URL",
    "启动程序不存在，请检查路径（或填写 steam:// 等 URL）": "Launch program does not exist. Check the path (or enter a URL such as steam://).",
    "已移出游戏库（如来自扫描目录，重新扫描会再次出现）": "Removed from library (if it comes from a scanned folder it will return after rescanning)",
    "已删除串流游戏": "Streaming game deleted",
    "Steam 游戏由本机 Steam 库自动管理，无法手动删除": "Steam games are managed by your local Steam library and cannot be removed manually",
    "选择": "Select",
    "Windows 原生程序": "Native Windows app",
    "Steam 客户端": "Steam client",
    "串流启动": "Streaming launcher",
    # unsupported folders
    "需要 EasyRPG Player 运行时，当前前端未集成": "Requires the EasyRPG Player runtime, which is not integrated",
    "需要 OpenBOR 引擎运行时，当前前端未集成": "Requires the OpenBOR engine runtime, which is not integrated",
    "PICO-8 为专有引擎，不随模拟器前端分发": "PICO-8 is a proprietary engine and is not bundled",
    "当前无稳定的 J2ME 核心": "No stable J2ME core is available",
    "目录内容为 Java 游戏合集，非 PSP 镜像": "This folder contains a Java game collection, not PSP images",
    # backup / saves / update / diagnostics
    "该游戏还没有可备份的存档或截图": "This game has no saves or screenshots to back up yet",
    "找不到该备份文件": "Backup file not found",
    "备份包内容无效": "Invalid backup archive content",
    "备份包路径不安全": "Unsafe path inside backup archive",
    "备份包与当前游戏不匹配": "The backup archive does not belong to this game",
    "备份包为空": "Backup archive is empty",
    "备份文件已损坏": "Backup file is corrupted",
    "备份文件已损坏，无法还原": "Backup file is corrupted and cannot be restored",
    "备份包缺少数据库文件，无法还原": "Backup archive is missing the database file and cannot be restored",
    "存档已还原": "Saves restored",
    "备份已还原": "Backup restored",
    "备份已删除": "Backup deleted",
    "游戏存档已备份": "Game saves backed up",
    "尚未配置更新清单地址": "No update manifest configured yet",
    "尚未配置更新源": "No update source configured yet",
    "更新清单文件过大": "Update manifest file is too large",
    "更新清单缺少 version 字段": "Update manifest is missing the version field",
    "更新清单未提供下载地址": "The update manifest provides no download URL",
    "该游戏还没有可备份的存档或截图。": "This game has no saves or screenshots to back up yet.",
    # metadata edit / batch / filters / covers
    "年份格式不正确": "Invalid year format",
    "年份需在 1950 到 2100 之间": "Year must be between 1950 and 2100",
    "评分格式不正确": "Invalid rating format",
    "评分需在 0 到 5 之间": "Rating must be between 0 and 5",
    "未选择任何游戏": "No games selected",
    "不支持的批量操作": "Unsupported batch operation",
    "图片文件不存在": "Image file does not exist",
    "图片文件过大（最大 12MB）": "Image file is too large (max 12MB)",
    "图片尺寸过小（至少 32×32）": "Image is too small (min 32×32)",
    "无法识别的图片文件，请选择 JPG / PNG / WEBP / BMP / GIF 图片": "Unrecognized image file. Please choose a JPG / PNG / WEBP / BMP / GIF image",
    "标题为空": "Empty title",
    "未找到相关图片": "No relevant image found",
    "图片无法下载或不合格": "Image could not be downloaded or is unsuitable",
    "网络/搜索接口异常": "Network / search service error",
    "其他错误": "Other error",
    "多碟播放列表缺少碟片文件：": "Disc file missing from playlist: ",
    "多碟播放列表为空": "Disc playlist is empty",
    "无法读取光盘播放列表：": "Cannot read disc playlist: ",
    "请求格式不受支持（需要 application/json）": "Unsupported request format (application/json required)",
    "从压缩包中解压游戏失败": "Failed to extract the game from the archive",
    "无法加载内容": "The core could not load this content",
    "没有游戏，启动虚拟核心": "No game content; core started without a game",
    "无法为中文路径创建 ASCII 硬链接（需要 NTFS 分区并拥有 ROM 目录写入权限）。": "Cannot create ASCII hard links for non-ASCII paths (requires an NTFS drive with write access to the ROM folder).",
    "未命名游戏": "Unnamed Game",
    "本地程序": "Local Program",
    "Steam 库": "Steam Library",
    "串流游戏": "Streaming Game",
    "串流入口": "Streaming Entry",
    "Windows 游戏": "Windows Games",
    "自定义启动器": "Custom Launcher",
    "当前系统不支持 Windows 原生程序": "Windows native programs are not supported on this system",
    "当前系统不支持 Steam 启动（Linux 版请使用串流/自定义启动器）": "Steam launching is not supported on this system (use a streaming/custom launcher on Linux)",
    "当前系统不支持添加 Windows 原生程序，请使用「添加串流游戏」配置自定义启动程序": "Windows native programs cannot be added on this system; use “Add Streaming Game” to configure a custom launcher instead",
    "未找到 RetroArch：请先安装系统 RetroArch（apt/dnf/pacman/flatpak），或在「设置 → 画面与声音」指定 RetroArch 可执行文件路径。": "RetroArch not found: install system RetroArch (apt/dnf/pacman/flatpak) first, or set the RetroArch executable path in Settings → Video & Audio.",
    "该目录中未找到可执行的 RetroArch": "No executable RetroArch found in that folder",
    "RetroArch 程序不存在或没有可执行权限": "The RetroArch executable does not exist or is not executable",
    "无法打开串流地址": "Cannot open the streaming address",
    "无法打开文件位置": "Cannot open the file location",
    "无法打开目录": "Cannot open the folder",
    "无法打开更新位置": "Cannot open the update location",
}

_EXTRA_PATTERNS = [
    (re.compile(r"^备份失败：(.+)$"), lambda m: f"Backup failed: {m.group(1)}"),
    (re.compile(r"^还原失败：(.+)$"), lambda m: f"Restore failed: {m.group(1)}"),
    (re.compile(r"^删除失败：(.+)$"), lambda m: f"Delete failed: {m.group(1)}"),
    (re.compile(r"^导出诊断包失败：(.+)$"), lambda m: f"Failed to export diagnostic bundle: {m.group(1)}"),
    (re.compile(r"^备份包包含不允许的路径：(.+)$"), lambda m: f"Backup archive contains a disallowed path: {m.group(1)}"),
    (re.compile(r"^还原数据库失败：(.+)$"), lambda m: f"Failed to restore database: {m.group(1)}"),
    (re.compile(r"^无法连接更新源：(.+)$"), lambda m: f"Cannot reach the update source: {m.group(1)}"),
    (re.compile(r"^找不到更新清单文件：(.+)$"), lambda m: f"Update manifest file not found: {m.group(1)}"),
    (re.compile(r"^无法读取更新清单：(.+)$"), lambda m: f"Cannot read update manifest: {m.group(1)}"),
    (re.compile(r"^更新清单格式不正确：(.+)$"), lambda m: f"Invalid update manifest format: {m.group(1)}"),
    (re.compile(r"^更新文件不存在：(.+)$"), lambda m: f"Update file does not exist: {m.group(1)}"),
    (re.compile(r"^无法打开下载页面：(.+)$"), lambda m: f"Cannot open download page: {m.group(1)}"),
    (re.compile(r"^无法打开更新位置：(.+)$"), lambda m: f"Cannot open update location: {m.group(1)}"),
    (re.compile(r"^字段内容过长：(.+)$"), lambda m: f"Field too long: {m.group(1)}"),
    (re.compile(r"^多碟播放列表缺少碟片文件：(.+)$"), lambda m: f"Disc file missing from playlist: {m.group(1)}"),
    (re.compile(r"^无法读取光盘播放列表：(.+)$"), lambda m: f"Cannot read disc playlist: {m.group(1)}"),
    (re.compile(r"^保存封面失败：(.+)$"), lambda m: f"Failed to save cover: {m.group(1)}"),
    (re.compile(r"^缺少 BIOS 文件：(.+)$"), lambda m: f"Missing BIOS files: {m.group(1)}"),
    (re.compile(r"^已移出 (\d+) 款外部游戏$"), lambda m: f"Removed {m.group(1)} external games"),
    (re.compile(r"^已移出 (\d+) 款外部游戏，(\d+) 款 ROM 游戏不支持移出（可改为隐藏）$"),
     lambda m: f"Removed {m.group(1)} external games; {m.group(2)} ROM games cannot be removed (use Hide instead)"),
    (re.compile(r"^已还原备份：(\d+) 个存档/截图文件$"), lambda m: f"Restored backup: {m.group(1)} save/screenshot files"),
    (re.compile(r"^已还原备份：(\d+) 个存档/截图文件，(\d+) 张封面$"),
     lambda m: f"Restored backup: {m.group(1)} save/screenshot files, {m.group(2)} covers"),
    (re.compile(r"^启动程序不存在，可能已被移动或删除：(.+)$"), lambda m: f"Program not found; it may have been moved or deleted: {m.group(1)}"),
    (re.compile(r"^程序启动后立即退出（代码 (\d+)），请确认该程序可在本机直接运行$"),
     lambda m: f"The program exited immediately after launch (code {m.group(1)}). Make sure it runs directly on this PC."),
    (re.compile(r"^程序异常退出（代码 (\d+)）$"), lambda m: f"The program exited unexpectedly (code {m.group(1)})"),
    (re.compile(r"^模拟器异常退出（代码 (\d+)）(.*)$"), lambda m: f"Emulator exited unexpectedly (code {m.group(1)}){m.group(2)}"),
    (re.compile(r"^下载失败（curl (\d+)）$"), lambda m: f"Download failed (curl {m.group(1)})"),
    (re.compile(r"^启动程序没有可执行权限（chmod \+x）：(.+)$"), lambda m: f"The launcher is not executable (chmod +x): {m.group(1)}"),
    (re.compile(r"^无法为游戏创建 ASCII 别名链接（需要 ROM 目录写入权限）。请检查目录权限：(.+)$"),
     lambda m: f"Cannot create an ASCII alias link for the game (write access to the ROM folder is required). Check permissions: {m.group(1)}"),
]

_PATTERNS = [
    (re.compile(r"^ROM 目录不存在，请检查路径：(.+)$"), lambda m: f"ROM directory does not exist. Please check the path: {m.group(1)}"),
    (re.compile(r"^默认核心 (.+) 尚未安装，请先到「模拟器核心」安装$"),
     lambda m: f"Default core {m.group(1)} is not installed. Install it on the Emulator Cores page first."),
    (re.compile(r"^缺少 BIOS 文件：(.+)$"),
     lambda m: "Missing BIOS files: " + m.group(1).replace("、", ", ")),
    (re.compile(r"^扫描异常：(.+)$"), lambda m: f"Scan error: {m.group(1)}"),
    (re.compile(r"^刷新失败：(.+)$"), lambda m: f"Refresh failed: {m.group(1)}"),
    (re.compile(r"^服务器内部错误：(.+)$"), lambda m: f"Internal server error: {m.group(1)}"),
    (re.compile(r"^启动失败：(.+)$"), lambda m: f"Launch failed: {m.group(1)}"),
    (re.compile(r"^下载失败（curl (\d+)）$"), lambda m: f"Download failed (curl {m.group(1)})"),
    (re.compile(r"^无法创建街机 ROM 的 ASCII 链接：(.+)$"),
     lambda m: f"Cannot create ASCII link for arcade ROM: {m.group(1)}"),
    (re.compile(r"^光盘镜像缺少轨道文件：(.+)$"), lambda m: f"Disc image is missing track file: {m.group(1)}"),
    (re.compile(r"^GDI 镜像缺少轨道文件：(.+)$"), lambda m: f"GDI image is missing track file: {m.group(1)}"),
    (re.compile(r"^无法为中文路径创建 ASCII 硬链接（需要 NTFS 分区并拥有 ROM 目录写入权限）。请检查磁盘格式或权限：(.+)$"),
     lambda m: "Cannot create an ASCII hardlink for the non-ASCII path (requires NTFS and write access to the ROM folder). Check disk format/permissions: " + m.group(1)),
    (re.compile(r"^模拟核心「(.+)」尚未安装$"), lambda m: f'Emulator core "{m.group(1)}" is not installed'),
    (re.compile(r"^无法启动 RetroArch：(.+)$"), lambda m: f"Cannot start RetroArch: {m.group(1)}"),
    (re.compile(r"^启动程序不存在，可能已被移动或删除：(.+)$"),
     lambda m: f"Launch program not found; it may have been moved or deleted: {m.group(1)}"),
    (re.compile(r"^无法启动程序：(.+)$"), lambda m: f"Cannot start program: {m.group(1)}"),
    (re.compile(r"^无法启动 Steam 客户端：(.+)$"), lambda m: f"Cannot start Steam client: {m.group(1)}"),
    (re.compile(r"^无法打开串流地址：(.+)$"), lambda m: f"Cannot open streaming URL: {m.group(1)}"),
    (re.compile(r"^程序启动后立即退出（代码 (\d+)），请确认该程序可在本机直接运行$"),
     lambda m: f"Program exited immediately after launch (code {m.group(1)}). Make sure it can run directly on this PC."),
    (re.compile(r"^程序异常退出（代码 (\d+)）$"), lambda m: f"Program exited unexpectedly (code {m.group(1)})"),
    (re.compile(r"^模拟器异常退出（代码 (\d+)）(.*)$"), lambda m: f"Emulator exited unexpectedly (code {m.group(1)}){m.group(2)}"),
    (re.compile(r"^模拟器意外退出：(.+)$"), lambda m: f"Emulator exited unexpectedly: {m.group(1)}"),
    (re.compile(r"^模拟器意外退出（回退核心启动失败：(.+)）$"), lambda m: f"Emulator exited unexpectedly (fallback core failed to start: {m.group(1)})"),
    (re.compile(r"^(.+)（回退核心启动失败：(.+)）$"), lambda m: f"{tr_text(m.group(1))} (fallback core failed to start: {m.group(2)})"),
    (re.compile(r"^已添加《(.+)》$"), lambda m: f'Added "{m.group(1)}"'),
    (re.compile(r"^已更新《(.+)》$"), lambda m: f'Updated "{m.group(1)}"'),
    (re.compile(r"^已添加串流游戏《(.+)》$"), lambda m: f'Added streaming game "{m.group(1)}"'),
    (re.compile(r"^已添加游戏目录，共发现 (\d+) 款游戏$"), lambda m: f"Game folder added: {m.group(1)} games found"),
]

_PATTERNS = _PATTERNS + _EXTRA_PATTERNS


def set_lang(lang):
    _local.lang = "en" if lang == "en" else "zh"


def get_lang():
    return getattr(_local, "lang", "zh")


def resolve_lang(settings=None, header_lang=None, accept_language=None):
    """Resolve effective UI language for a request."""
    hl = (header_lang or "").strip().lower()
    if hl.startswith("en"):
        return "en"
    if hl.startswith("zh"):
        return "zh"
    pref = ((settings or {}).get("language") or "auto").lower()
    if pref in ("zh", "en"):
        return pref
    al = (accept_language or "").strip().lower()
    if al.startswith("zh"):
        return "zh"
    if al:
        return "en"
    return "zh"


def platform_name(platform_id, zh_name, lang=None):
    lang = lang or get_lang()
    if lang == "en":
        en = PLATFORM_EN.get(platform_id)
        if en:
            return en[0]
    return zh_name


def platform_desc(platform_id, zh_desc, lang=None):
    lang = lang or get_lang()
    if lang == "en":
        en = PLATFORM_EN.get(platform_id)
        if en:
            return en[1]
    return zh_desc


def core_desc(core_id, zh_desc, lang=None):
    lang = lang or get_lang()
    if lang == "en" and core_id in CORE_DESC_EN:
        return CORE_DESC_EN[core_id]
    return zh_desc


def tr_text(text):
    if not isinstance(text, str) or not text:
        return text
    if get_lang() != "en":
        return text
    if text in _EXACT:
        return _EXACT[text]
    for rx, fn in _PATTERNS:
        m = rx.match(text)
        if m:
            try:
                return fn(m)
            except Exception:
                return text
    return text


def _tr_desc(text):
    if get_lang() != "en" or not isinstance(text, str):
        return text
    _ensure_maps()
    return _DESC_MAP.get(text, text)


_CJK_RE = re.compile(r"[\u3400-\u9fff]")


def _tr_description(text):
    """游戏简介：英文界面下隐藏纯中文简介，由前端显示英文占位说明。"""
    if get_lang() != "en" or not isinstance(text, str):
        return text
    return "" if _CJK_RE.search(text) else text


def _tr_name(text):
    if get_lang() != "en" or not isinstance(text, str):
        return text
    _ensure_maps()
    if text in _NAME_MAP:
        return _NAME_MAP[text]
    if text in COLLECTION_EN:
        return COLLECTION_EN[text]
    return text


def _tr_platform_name(text):
    if get_lang() != "en" or not isinstance(text, str):
        return text
    _ensure_maps()
    return _NAME_MAP.get(text) or tr_text(text)


def _tr_genre(text):
    if get_lang() != "en" or not isinstance(text, str):
        return text
    return GENRE_EN.get(text, text)


def _tr_core_name(text):
    if get_lang() != "en" or not isinstance(text, str):
        return text
    return EXTERNAL_LABELS_EN.get(text, text)


def translate_payload(obj):
    """Translate localizable fields of an API payload when current language is English."""
    if get_lang() != "en":
        return obj
    if isinstance(obj, list):
        return [translate_payload(x) for x in obj]
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in ("error", "message", "reason"):
                out[k] = tr_text(v) if isinstance(v, str) else v
            elif k == "platform_name":
                out[k] = _tr_platform_name(v) if isinstance(v, str) else v
            elif k in ("collection", "subcategory"):
                out[k] = _tr_name(v) if isinstance(v, str) else v
            elif k == "genre":
                out[k] = _tr_genre(v) if isinstance(v, str) else v
            elif k == "warnings":
                out[k] = [tr_text(x) if isinstance(x, str) else x for x in v] if isinstance(v, list) else v
            elif k == "desc":
                out[k] = _tr_desc(v) if isinstance(v, str) else v
            elif k == "description":
                out[k] = _tr_description(v) if isinstance(v, str) else v
            elif k == "name":
                out[k] = _tr_name(v) if isinstance(v, str) else v
            elif k == "core_name":
                out[k] = _tr_core_name(v) if isinstance(v, str) else v
            elif k == "platform_names":
                out[k] = [_tr_name(x) for x in v] if isinstance(v, list) else v
            else:
                out[k] = translate_payload(v)
        return out
    return obj
