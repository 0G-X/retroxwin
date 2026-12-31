# -*- coding: utf-8 -*-
"""Platform / core catalog and title helpers for RetroX Win."""
import re

# ---------------------------------------------------------------------------
# Core catalog
# ---------------------------------------------------------------------------
CORE_INFO = {
    "fceumm": {
        "name": "FCEUmm",
        "desc": "FC / NES 核心，对汉化、改版与合卡 ROM 兼容性出色",
        "platforms": ["nes"],
    },
    "snes9x": {
        "name": "Snes9x",
        "desc": "SFC / SNES 核心，速度快、兼容面广，支持特殊芯片",
        "platforms": ["snes"],
    },
    "gambatte": {
        "name": "Gambatte",
        "desc": "GB / GBC 高精度核心，支持即时存档与色彩校正",
        "platforms": ["gb", "gbc"],
    },
    "mgba": {
        "name": "mGBA",
        "desc": "GBA 核心，兼容汉化、改版 ROM 与实时时钟",
        "platforms": ["gba"],
    },
    "genesis_plus_gx": {
        "name": "Genesis Plus GX",
        "desc": "MD / Genesis、Sega CD、SMS、Game Gear 多合一核心",
        "platforms": ["genesis", "segacd", "mastersystem", "gamegear"],
    },
    "mupen64plus_next": {
        "name": "Mupen64Plus-Next",
        "desc": "N64 核心，支持高分辨率渲染与手柄震动",
        "platforms": ["n64"],
    },
    "pcsx_rearmed": {
        "name": "PCSX-ReARMed",
        "desc": "PS1 核心，原生支持 PBP 合盘格式，运行效率高",
        "platforms": ["psx"],
    },
    "mednafen_psx_hw": {
        "name": "Beetle PSX HW",
        "desc": "PS1 高精度硬件渲染核心（备选）",
        "platforms": ["psx"],
    },
    "flycast": {
        "name": "Flycast",
        "desc": "Dreamcast / NAOMI 核心，支持 CDI、CHD 与 ZIP 格式",
        "platforms": ["dreamcast", "naomi"],
    },
    "fbneo": {
        "name": "FinalBurn Neo",
        "desc": "街机核心，覆盖 CPS1/2/3、Neo Geo、PGM 与 FB Neo 合集",
        "platforms": ["cps1", "cps2", "cps3", "neogeo", "fbneo", "pgm", "mame"],
    },
    "melonds": {
        "name": "melonDS",
        "desc": "NDS 核心，双屏渲染、触控与麦克风支持完善",
        "platforms": ["nds"],
    },
    "ppsspp": {
        "name": "PPSSPP",
        "desc": "PSP 核心，支持 CSO / ISO 镜像与高分辨率渲染",
        "platforms": ["psp"],
    },
    "mednafen_saturn": {
        "name": "Beetle Saturn",
        "desc": "Sega Saturn 高精度核心，支持 CHD 镜像",
        "platforms": ["saturn"],
    },
    "stella": {
        "name": "Stella",
        "desc": "Atari 2600 核心",
        "platforms": ["atari2600"],
    },
    "prosystem": {
        "name": "ProSystem",
        "desc": "Atari 7800 核心",
        "platforms": ["atari7800"],
    },
    "handy": {
        "name": "Handy",
        "desc": "Atari Lynx 核心",
        "platforms": ["atarilynx"],
    },
    "mednafen_pce": {
        "name": "Beetle PCE",
        "desc": "PC Engine / PC Engine CD 高精度核心",
        "platforms": ["pcengine", "pcenginecd"],
    },
    "mednafen_ngp": {
        "name": "Beetle NeoPop",
        "desc": "Neo Geo Pocket / Color 核心",
        "platforms": ["ngp", "ngpc"],
    },
    "mednafen_vb": {
        "name": "Beetle VB",
        "desc": "Virtual Boy 核心",
        "platforms": ["virtualboy"],
    },
    "mednafen_wswan": {
        "name": "Beetle WonderSwan",
        "desc": "WonderSwan / WonderSwan Color 核心",
        "platforms": ["wonderswan", "wonderswancolor"],
    },
    "fmsx": {
        "name": "fMSX",
        "desc": "MSX / MSX2 核心，使用 MSX BIOS",
        "platforms": ["msx"],
    },
    "bluemsx": {
        "name": "blueMSX",
        "desc": "MSX 备选核心",
        "platforms": ["msx"],
    },
    "gw": {
        "name": "Game & Watch",
        "desc": "Game & Watch 掌机核心，支持 .mgw 游戏",
        "platforms": ["gameandwatch"],
    },
    "mame2003_plus": {
        "name": "MAME 2003-Plus",
        "desc": "MAME 经典核心，适合 0.78 版街机 ROM 集",
        "platforms": ["mame"],
    },
    "mame2010": {
        "name": "MAME 2010",
        "desc": "MAME 2010 核心，作为 MAME 备选",
        "platforms": ["mame"],
    },
    "np2kai": {
        "name": "Neko Project II kai",
        "desc": "PC-98 核心（实验性）",
        "platforms": ["pc98"],
    },
    "dosbox_pure": {
        "name": "DOSBox Pure",
        "desc": "DOS 游戏核心，内置 DOSBox，直接运行 DOS 经典游戏",
        "platforms": ["dos"],
    },
    "desmume2015": {
        "name": "DeSmuME 2015",
        "desc": "NDS 备选核心",
        "platforms": ["nds"],
    },
}

# ---------------------------------------------------------------------------
# Platform catalog
# ---------------------------------------------------------------------------
PLATFORMS = [
    {
        "id": "nes", "name": "FC / NES", "short": "FC", "group": "console", "brand": "Nintendo",
        "color": "#ef5350", "color2": "#7f1d1d", "icon": "console",
        "folders": ["nes", "nesh", "famicom"], "cores": ["fceumm"],
        "desc": "红白机经典合集：精选、汉化、改版与中文 RPG",
    },
    {
        "id": "snes", "name": "SFC / SNES", "short": "SFC", "group": "console", "brand": "Nintendo",
        "color": "#8b7cf6", "color2": "#3b2a8c", "icon": "console",
        "folders": ["sfc", "snes", "snesh"], "cores": ["snes9x"],
        "desc": "16 位黄金时代：SFC 精选、汉化与改版",
    },
    {
        "id": "gba", "name": "GBA", "short": "GBA", "group": "handheld", "brand": "Nintendo",
        "color": "#a78bfa", "color2": "#4c1d95", "icon": "handheld",
        "folders": ["gba", "gbah"], "cores": ["mgba"],
        "desc": "Game Boy Advance：汉化、Top100 与改版",
    },
    {
        "id": "gb", "name": "Game Boy", "short": "GB", "group": "handheld", "brand": "Nintendo",
        "color": "#94a3b8", "color2": "#334155", "icon": "handheld",
        "folders": ["gb", "gbh"], "cores": ["gambatte"],
        "desc": "初代 Game Boy 分类合集与改版",
    },
    {
        "id": "gbc", "name": "Game Boy Color", "short": "GBC", "group": "handheld", "brand": "Nintendo",
        "color": "#f59e0b", "color2": "#78350f", "icon": "handheld",
        "folders": ["gbc"], "cores": ["gambatte"],
        "desc": "GBC 中文游戏与全集",
    },
    {
        "id": "n64", "name": "Nintendo 64", "short": "N64", "group": "console", "brand": "Nintendo",
        "color": "#34d399", "color2": "#065f46", "icon": "console",
        "folders": ["n64"], "cores": ["mupen64plus_next"],
        "desc": "N64 精选合集，含神游中文与分类专题",
    },
    {
        "id": "genesis", "name": "MD / Genesis", "short": "MD", "group": "console", "brand": "SEGA",
        "color": "#60a5fa", "color2": "#1e3a8a", "icon": "console",
        "folders": ["genesis", "genh", "megadrive"], "cores": ["genesis_plus_gx"],
        "desc": "Mega Drive / Genesis 分类合集、精选与改版",
    },
    {
        "id": "psx", "name": "PlayStation", "short": "PS1", "group": "disc", "brand": "Sony",
        "color": "#818cf8", "color2": "#1e1b4b", "icon": "disc",
        "folders": ["psx"], "cores": ["pcsx_rearmed", "mednafen_psx_hw"],
        "bios": ["scph5500.bin", "scph5501.bin", "scph5502.bin"],
        "desc": "PS1 光盘精选，PBP 合盘格式开箱即玩",
    },
    {
        "id": "nds", "name": "Nintendo DS", "short": "NDS", "group": "handheld", "brand": "Nintendo",
        "color": "#fb7185", "color2": "#881337", "icon": "handheld",
        "folders": ["nds"], "cores": ["melonds", "desmume2015"],
        "bios": ["bios7.bin", "bios9.bin", "firmware.bin"],
        "desc": "NDS 中文精选，双屏渲染",
    },
    {
        "id": "psp", "name": "PSP", "short": "PSP", "group": "handheld", "brand": "Sony",
        "color": "#38bdf8", "color2": "#0c4a6e", "icon": "handheld",
        "folders": ["psp"], "cores": ["ppsspp"],
        "desc": "PSP 精选，CSO / ISO 镜像",
    },
    {
        "id": "dreamcast", "name": "Dreamcast", "short": "DC", "group": "disc", "brand": "SEGA",
        "color": "#fb923c", "color2": "#7c2d12", "icon": "disc",
        "folders": ["dreamcast"], "cores": ["flycast"],
        "bios": ["dc_boot.bin", "dc_flash.bin"],
        "desc": "Dreamcast 经典，CDI 与 CHD 镜像",
    },
    {
        "id": "saturn", "name": "Sega Saturn", "short": "SS", "group": "disc", "brand": "SEGA",
        "color": "#6366f1", "color2": "#312e81", "icon": "disc",
        "folders": ["saturn"], "cores": ["mednafen_saturn"],
        "bios": ["sega_101.bin", "mpr-17933.bin"],
        "desc": "Sega Saturn 中文精选，CHD 镜像",
    },
    {
        "id": "segacd", "name": "Sega CD", "short": "SCD", "group": "disc", "brand": "SEGA",
        "color": "#f87171", "color2": "#7f1d1d", "icon": "disc",
        "folders": ["segacd"], "cores": ["genesis_plus_gx"],
        "bios": ["bios_CD_U.bin", "bios_CD_J.bin", "bios_CD_E.bin"],
        "desc": "Mega-CD / Sega CD 光盘游戏",
    },
    {
        "id": "pcengine", "name": "PC Engine", "short": "PCE", "group": "console", "brand": "NEC",
        "color": "#f472b6", "color2": "#831843", "icon": "console",
        "folders": ["pcengine"], "cores": ["mednafen_pce"],
        "desc": "PC Engine / TurboGrafx-16 分类合集",
    },
    {
        "id": "pcenginecd", "name": "PC Engine CD", "short": "PCE-CD", "group": "disc", "brand": "NEC",
        "color": "#ec4899", "color2": "#701a45", "icon": "disc",
        "folders": ["pcenginecd"], "cores": ["mednafen_pce"],
        "bios": ["syscard3.pce"],
        "desc": "PC Engine CD 光盘游戏",
    },
    {
        "id": "wonderswan", "name": "WonderSwan", "short": "WS", "group": "handheld", "brand": "Bandai",
        "color": "#2dd4bf", "color2": "#134e4a", "icon": "handheld",
        "folders": ["wonderswan"], "cores": ["mednafen_wswan"],
        "desc": "Bandai WonderSwan 掌机精选",
    },
    {
        "id": "wonderswancolor", "name": "WonderSwan Color", "short": "WSC", "group": "handheld", "brand": "Bandai",
        "color": "#14b8a6", "color2": "#115e59", "icon": "handheld",
        "folders": ["wonderswancolor"], "cores": ["mednafen_wswan"],
        "desc": "WonderSwan Color 彩色掌机精选",
    },
    {
        "id": "ngp", "name": "Neo Geo Pocket", "short": "NGP", "group": "handheld", "brand": "SNK",
        "color": "#facc15", "color2": "#713f12", "icon": "handheld",
        "folders": ["ngp"], "cores": ["mednafen_ngp"],
        "desc": "Neo Geo Pocket 掌机精选",
    },
    {
        "id": "ngpc", "name": "Neo Geo Pocket Color", "short": "NGPC", "group": "handheld", "brand": "SNK",
        "color": "#eab308", "color2": "#713f12", "icon": "handheld",
        "folders": ["ngpc"], "cores": ["mednafen_ngp"],
        "desc": "Neo Geo Pocket Color 掌机精选",
    },
    {
        "id": "virtualboy", "name": "Virtual Boy", "short": "VB", "group": "handheld", "brand": "Nintendo",
        "color": "#ef4444", "color2": "#7f1d1d", "icon": "handheld",
        "folders": ["virtualboy"], "cores": ["mednafen_vb"],
        "desc": "Virtual Boy 红色立体掌机",
    },
    {
        "id": "cps1", "name": "CPS1 街机", "short": "CPS1", "group": "arcade", "brand": "Capcom",
        "color": "#fbbf24", "color2": "#78350f", "icon": "arcade",
        "folders": ["cps1"], "cores": ["fbneo"],
        "desc": "Capcom Play System 1 街机合集",
    },
    {
        "id": "cps2", "name": "CPS2 街机", "short": "CPS2", "group": "arcade", "brand": "Capcom",
        "color": "#fb923c", "color2": "#7c2d12", "icon": "arcade",
        "folders": ["cps2"], "cores": ["fbneo"],
        "desc": "Capcom Play System 2 街机合集",
    },
    {
        "id": "cps3", "name": "CPS3 街机", "short": "CPS3", "group": "arcade", "brand": "Capcom",
        "color": "#f97316", "color2": "#7c2d12", "icon": "arcade",
        "folders": ["cps3"], "cores": ["fbneo"],
        "desc": "Capcom Play System 3 街机合集",
    },
    {
        "id": "neogeo", "name": "Neo Geo", "short": "NEO", "group": "arcade", "brand": "SNK",
        "color": "#fde047", "color2": "#713f12", "icon": "arcade",
        "folders": ["neogeo"], "cores": ["fbneo"],
        "desc": "SNK Neo Geo AES / MVS 街机合集",
    },
    {
        "id": "fbneo", "name": "FB Neo 街机", "short": "FBN", "group": "arcade", "brand": "Arcade",
        "color": "#f43f5e", "color2": "#881337", "icon": "arcade",
        "folders": ["fbneo"], "cores": ["fbneo"],
        "desc": "FinalBurn Neo 大型街机合集",
    },
    {
        "id": "mame", "name": "MAME 街机", "short": "MAME", "group": "arcade", "brand": "Arcade",
        "color": "#eab308", "color2": "#713f12", "icon": "arcade",
        "folders": ["mame"], "cores": ["mame2003_plus", "mame2010", "fbneo"],
        "desc": "MAME 经典街机合集",
    },
    {
        "id": "pgm", "name": "PGM 街机", "short": "PGM", "group": "arcade", "brand": "IGS",
        "color": "#f59e0b", "color2": "#78350f", "icon": "arcade",
        "folders": ["pgm"], "cores": ["fbneo"],
        "desc": "IGS PolyGame Master 街机合集",
    },
    {
        "id": "naomi", "name": "NAOMI 街机", "short": "NAOMI", "group": "arcade", "brand": "SEGA",
        "color": "#f472b6", "color2": "#831843", "icon": "arcade",
        "folders": ["naomi"], "cores": ["flycast"],
        "bios": ["dc_boot.bin", "dc_flash.bin", "naomi_boot.bin"],
        "desc": "SEGA NAOMI 街机基板，Flycast 驱动",
    },
    {
        "id": "gamegear", "name": "Game Gear", "short": "GG", "group": "handheld", "brand": "SEGA",
        "color": "#3b82f6", "color2": "#1e3a8a", "icon": "handheld",
        "folders": ["gamegear"], "cores": ["genesis_plus_gx"],
        "desc": "SEGA Game Gear 掌机精选",
    },
    {
        "id": "mastersystem", "name": "Master System", "short": "SMS", "group": "console", "brand": "SEGA",
        "color": "#2563eb", "color2": "#1e3a8a", "icon": "console",
        "folders": ["mastersystem"], "cores": ["genesis_plus_gx"],
        "desc": "SEGA Master System 经典合集",
    },
    {
        "id": "atari2600", "name": "Atari 2600", "short": "2600", "group": "console", "brand": "Atari",
        "color": "#d97706", "color2": "#78350f", "icon": "console",
        "folders": ["atari2600"], "cores": ["stella"],
        "desc": "Atari 2600 经典游戏",
    },
    {
        "id": "atari7800", "name": "Atari 7800", "short": "7800", "group": "console", "brand": "Atari",
        "color": "#b45309", "color2": "#78350f", "icon": "console",
        "folders": ["atari7800"], "cores": ["prosystem"],
        "desc": "Atari 7800 经典合集",
    },
    {
        "id": "atarilynx", "name": "Atari Lynx", "short": "LYNX", "group": "handheld", "brand": "Atari",
        "color": "#ca8a04", "color2": "#713f12", "icon": "handheld",
        "folders": ["atarilynx"], "cores": ["handy"],
        "bios": ["lynxboot.img"],
        "desc": "Atari Lynx 彩色掌机",
    },
    {
        "id": "gameandwatch", "name": "Game & Watch", "short": "G&W", "group": "handheld", "brand": "Nintendo",
        "color": "#84cc16", "color2": "#365314", "icon": "handheld",
        "folders": ["gameandwatch"], "cores": ["gw"],
        "desc": "Game & Watch 掌上液晶游戏",
    },
    {
        "id": "msx", "name": "MSX", "short": "MSX", "group": "computer", "brand": "ASCII / Microsoft",
        "color": "#22d3ee", "color2": "#164e63", "icon": "computer",
        "folders": ["msx"], "cores": ["fmsx", "bluemsx"],
        "bios": ["MSX.ROM", "MSX2.ROM", "MSX2EXT.ROM", "DISK.ROM"],
        "desc": "MSX / MSX2 经典合集",
    },
    {
        "id": "pc98", "name": "PC-98", "short": "PC98", "group": "computer", "brand": "NEC",
        "color": "#64748b", "color2": "#1e293b", "icon": "computer",
        "folders": ["pc98"], "cores": ["np2kai"],
        "bios": ["KANJI.ROM"],
        "desc": "NEC PC-98 经典游戏（实验性）",
    },
    {
        "id": "dos", "name": "DOS 游戏", "short": "DOS", "group": "computer", "brand": "MS-DOS",
        "color": "#f59e0b", "color2": "#78350f", "icon": "terminal",
        "folders": ["pc"], "cores": ["dosbox_pure"],
        "desc": "DOS 经典 PC 游戏，由 DOSBox Pure 核心运行",
    },
    {
        "id": "windows", "name": "Windows 游戏", "short": "WIN", "group": "pc", "brand": "Microsoft Windows",
        "color": "#38bdf8", "color2": "#0c4a6e", "icon": "windows",
        "folders": [], "cores": [], "external": True,
        "desc": "本地原生 Windows 游戏（.exe / .lnk / .bat），直接以原生方式运行",
    },
    {
        "id": "steam", "name": "Steam 游戏", "short": "STEAM", "group": "pc", "brand": "Valve Steam",
        "color": "#66c0f4", "color2": "#1b2838", "icon": "steam",
        "folders": [], "cores": [], "external": True,
        "desc": "自动识别本机已安装的 Steam 游戏，并通过 Steam 客户端启动",
    },
    {
        "id": "stream", "name": "串流游戏", "short": "LINK", "group": "pc", "brand": "远程串流",
        "color": "#f472b6", "color2": "#831843", "icon": "cast",
        "folders": [], "cores": [], "external": True,
        "desc": "Moonlight、Steam Link、Parsec 等串流游戏入口，自定义启动命令",
    },
]

# 无需模拟器核心、以原生进程方式启动的外部平台
EXTERNAL_PLATFORMS = ("windows", "steam", "stream")

PLATFORM_BY_ID = {p["id"]: p for p in PLATFORMS}
PLATFORM_ORDER = {p["id"]: i for i, p in enumerate(PLATFORMS)}

# Folder name -> platform id
FOLDER_TO_PLATFORM = {}
for _p in PLATFORMS:
    for _f in _p["folders"]:
        FOLDER_TO_PLATFORM[_f] = _p["id"]

# Extensions considered as games for each platform (lower-case, with dot).
COMMON_CART = {".zip", ".7z", ".nes", ".unf", ".unif", ".fds", ".smc", ".sfc", ".fig", ".swc",
               ".gb", ".gbc", ".gba", ".md", ".gen", ".bin", ".smd", ".gg", ".sms", ".a26",
               ".a78", ".lnx", ".ngp", ".ngc", ".ws", ".wsc", ".vb", ".mgw", ".rom", ".pce",
               ".sgx", ".v64", ".z64", ".n64", ".unf"}
PLATFORM_EXTS = {
    "psx": {".pbp", ".chd", ".cue", ".bin", ".img", ".iso", ".m3u"},
    "psp": {".cso", ".iso", ".pbp"},
    "nds": {".zip", ".nds", ".7z"},
    "dreamcast": {".cdi", ".chd", ".gdi", ".cue", ".bin", ".m3u"},
    "saturn": {".chd", ".cue", ".bin", ".iso", ".m3u"},
    "segacd": {".chd", ".cue", ".bin", ".iso", ".m3u"},
    "pcenginecd": {".cue", ".chd", ".bin", ".iso", ".m3u"},
    "naomi": {".zip", ".chd", ".7z", ".lst"},
    "msx": {".rom", ".mx1", ".mx2", ".dsk", ".cas", ".zip"},
    "pc98": {".hdi", ".fdi", ".hdm", ".d88", ".zip"},
    "atari2600": {".a26", ".bin", ".zip"},
    "atari7800": {".a78", ".bin", ".zip"},
    "atarilynx": {".lnx", ".zip"},
    "gameandwatch": {".mgw", ".zip"},
    "gamegear": {".gg", ".zip"},
    "mastersystem": {".sms", ".zip"},
    "cps1": {".zip", ".7z"},
    "cps2": {".zip", ".7z"},
    "cps3": {".zip", ".7z"},
    "neogeo": {".zip", ".7z"},
    "fbneo": {".zip", ".7z"},
    "mame": {".zip", ".7z"},
    "pgm": {".zip", ".7z"},
    "dos": {".bat"},
}

UNSUPPORTED = [
    {"folder": "easyrpg", "name": "EasyRPG", "reason": "需要 EasyRPG Player 运行时，当前前端未集成"},
    {"folder": "openbor", "name": "OpenBOR", "reason": "需要 OpenBOR 引擎运行时，当前前端未集成"},
    {"folder": "pico-8", "name": "PICO-8", "reason": "PICO-8 为专有引擎，不随模拟器前端分发"},
    {"folder": "java", "name": "Java 游戏", "reason": "当前无稳定的 J2ME 核心"},
    {"folder": "pspminis", "name": "Java 合集", "reason": "目录内容为 Java 游戏合集，非 PSP 镜像"},
]

# Folder priority for de-duplication (higher wins).
FOLDER_PRIORITY = {
    "nes": 100, "famicom": 70, "nesh": 50,
    "snes": 100, "sfc": 95, "snesh": 50,
    "gb": 100, "gbh": 50,
    "gba": 100, "gbah": 50,
    "genesis": 100, "megadrive": 85, "genh": 50,
    "gbc": 100,
}

COLLECTION_PRIORITY = {"精选": 12, "精选合集": 12, "中文": 11, "汉化": 10, "原版精选": 8,
                       "原版": 8, "候选": 6, "改版": 5, "改版合集": 5, "全集": 4,
                       "分类合集": 4, "中文 RPG": 6, "光盘精选": 8, "街机精选": 8}

FAMICOM_CATS = {
    "01外星科技RPG": "外星科技", "02南晶科技RPG": "南晶科技",
    "03晶科泰RPG": "晶科泰", "04其它公司RPG": "其他公司",
}


def classify(folder, rel_dir):
    """Return (platform_id, collection, subcategory, priority) for a ROM."""
    parts = [p for p in rel_dir.replace("\\", "/").split("/") if p]
    sub = parts[0] if parts else ""
    base = FOLDER_PRIORITY.get(folder, 100)
    if folder == "nes":
        coll = {"chinese": "汉化", "top100": "精选", "unl&hack": "改版", "alternative": "候选"}.get(sub, "原版")
        return "nes", coll, "", base + COLLECTION_PRIORITY.get(coll, 0)
    if folder == "famicom":
        cat = FAMICOM_CATS.get(sub, sub or "中文 RPG")
        return "nes", "中文 RPG", cat, base + COLLECTION_PRIORITY["中文 RPG"]
    if folder == "nesh":
        return "nes", "改版合集", sub, base + COLLECTION_PRIORITY["改版合集"]
    if folder == "snes":
        coll = {"chinese": "汉化", "top100": "精选", "alternative": "候选"}.get(sub, "原版精选")
        return "snes", coll, "", base + COLLECTION_PRIORITY.get(coll, 0)
    if folder == "sfc":
        return "snes", "精选合集", "", base + COLLECTION_PRIORITY["精选合集"]
    if folder == "snesh":
        return "snes", "改版", "", base + COLLECTION_PRIORITY["改版"]
    if folder == "gb":
        return "gb", "分类合集", sub, base + COLLECTION_PRIORITY["分类合集"]
    if folder == "gbh":
        return "gb", "改版", "", base + COLLECTION_PRIORITY["改版"]
    if folder == "gbc":
        coll = "中文" if "中文" in sub else ("全集" if "全集" in sub else "精选")
        return "gbc", coll, "", base + COLLECTION_PRIORITY.get(coll, 0)
    if folder == "gba":
        coll = {"chinese": "汉化", "top100": "精选", "alternative": "候选", "unl&hack": "改版"}.get(sub, "原版精选")
        return "gba", coll, "", base + COLLECTION_PRIORITY.get(coll, 0)
    if folder == "gbah":
        return "gba", "改版", "", base + COLLECTION_PRIORITY["改版"]
    if folder == "genesis":
        return "genesis", "分类合集", sub, base + COLLECTION_PRIORITY["分类合集"]
    if folder == "genh":
        return "genesis", "改版", "", base + COLLECTION_PRIORITY["改版"]
    if folder == "megadrive":
        return "genesis", "精选合集", "", base + COLLECTION_PRIORITY["精选合集"]
    if folder in ("n64", "pcengine"):
        if sub:
            return folder, "分类合集", sub, base + 4
        return folder, "精选", "", base + 8
    plat = FOLDER_TO_PLATFORM.get(folder)
    if not plat:
        return None, None, None, 0
    group = PLATFORM_BY_ID[plat]["group"]
    coll = "街机精选" if group == "arcade" else ("光盘精选" if group == "disc" else "精选")
    return plat, coll, "", base + 8


def platform_exts(platform_id):
    if platform_id in PLATFORM_EXTS:
        return PLATFORM_EXTS[platform_id]
    return COMMON_CART


# ---------------------------------------------------------------------------
# Title helpers
# ---------------------------------------------------------------------------
_SORT_PREFIX_RE = re.compile(r"^[A-Za-z0-9]\s+")
_BRACKET_RE = re.compile(r"[\[\(【（]([^\[\]\(\)【】（）]{1,32})[\]\)】）]")
_CJK_RE = re.compile(r"[\u3400-\u9fff]")
_ROMAN_RE = re.compile(r"^[\(（]?(USA|Europe|Japan|World|Asia|Korea|China|Taiwan|Hong Kong|En|Fr|De|Es|It|Ja|Zh|Rev|Beta|Proto|Unl|Hack|v\d|Disc)[^\)）]*[\)）]?", re.I)


def clean_title(raw):
    """Return (display_title, tags, raw_clean)."""
    raw = (raw or "").strip()
    s = _SORT_PREFIX_RE.sub("", raw, count=1).strip()
    if not s:
        s = raw
    tags = []
    def _collect(m):
        t = m.group(1).strip()
        if t and len(t) <= 24:
            tags.append(t)
        return " "
    # Remove bracket groups for the main title, keep them as tags.
    main = _BRACKET_RE.sub(_collect, s)
    main = re.sub(r"\s+", " ", main).strip(" -_·:：")
    # Remove trailing region markers without brackets, e.g. " - USA"
    if not main:
        main = s
    # Deduplicate tags while keeping order.
    seen = set()
    uniq = []
    for t in tags:
        tl = t.lower()
        if tl not in seen:
            seen.add(tl)
            uniq.append(t)
    return main, uniq, s


def fallback_title(filename):
    stem = filename.rsplit(".", 1)[0]
    stem = re.sub(r"^\d{3,4}\s*[-_.]\s*", "", stem)
    stem = re.sub(r"[_]+", " ", stem).strip()
    return stem or filename


# ---------------------------------------------------------------------------
# Search alias groups (any term in a group expands to the other terms)
# ---------------------------------------------------------------------------
ALIAS_GROUPS = [
    ("mario", "马里奥", "玛丽", "马力欧", "瑪利歐"),
    ("zelda", "塞尔达", "萨尔达"),
    ("pokemon", "口袋妖怪", "宠物小精灵", "神奇宝贝", "宝可梦"),
    ("contra", "魂斗罗"),
    ("castlevania", "恶魔城", "悪魔城"),
    ("megaman", "rockman", "洛克人"),
    ("final fantasy", "最终幻想", "太空战士"),
    ("dragon quest", "勇者斗恶龙"),
    ("metal gear", "合金装备", "潜龙谍影"),
    ("resident evil", "biohazard", "生化危机"),
    ("street fighter", "街头霸王", "快打旋风"),
    ("king of fighters", "kof", "拳皇"),
    ("metal slug", "合金弹头"),
    ("fire emblem", "火焰纹章", "圣火徽章"),
    ("metroid", "银河战士"),
    ("kirby", "星之卡比", "卡比"),
    ("donkey kong", "大金刚", "森喜刚"),
    ("sonic", "索尼克", "音速小子"),
    ("crash bandicoot", "古惑狼"),
    ("dynasty warriors", "三国志", "三国无双"),
    ("mario kart", "马里奥赛车", "马力欧卡丁车"),
    ("chrono trigger", "时空之轮", "超时空之钥"),
    ("secret of mana", "圣剑传说"),
    ("tactics ogre", "皇家骑士团", "奥伽战争"),
    ("super robot wars", "超级机器人大战", "机战"),
    ("gundam", "高达"),
    ("dragon ball", "龙珠", "七龙珠"),
    ("slam dunk", "灌篮高手"),
    ("captain tsubasa", "足球小将", "天使之翼"),
    ("saint seiya", "圣斗士星矢", "圣斗士"),
    ("fatal fury", "饿狼传说"),
    ("samurai shodown", "侍魂"),
    ("last blade", "月华剑士"),
    ("art of fighting", "龙虎之拳"),
    ("dungeon & dragons", "dungeons & dragons", "恐龙快打", "吞食天地"),
    ("knights of valour", "三国战纪"),
    ("raiden", "雷电"),
    ("do donpachi", "怒首领蜂", "首领蜂"),
    ("tetris", "俄罗斯方块"),
    ("pac-man", "pacman", "吃豆人"),
    ("bomberman", "炸弹人"),
    ("ninja gaiden", "忍者龙剑传"),
    ("double dragon", "双截龙"),
    ("streets of rage", "怒之铁拳"),
    ("golden axe", "战斧"),
    ("shining force", "光明力量"),
    ("langrisser", "梦幻模拟战"),
    ("phantasy star", "梦幻之星"),
    ("ys", "伊苏"),
    ("tales of", "传说系列", "幻想传说", "宿命传说"),
    ("grandia", "格兰蒂亚"),
    ("persona", "女神异闻录"),
    ("shin megami tensei", "真女神转生"),
    ("ace attorney", "逆转裁判"),
    ("professor layton", "雷顿教授"),
    ("harvest moon", "牧场物语", "矿石镇"),
    ("golden sun", "黄金太阳"),
    ("advance wars", "高级战争"),
    ("wario", "瓦里奥"),
    ("rhythm heaven", "节奏天国"),
    ("resident evil", "生化危机"),
    ("silent hill", "寂静岭"),
    ("parasite eve", "寄生前夜"),
    ("dino crisis", "恐龙危机"),
    ("valkyrie profile", "北欧女神"),
    ("star ocean", "星之海洋"),
    ("front mission", "前线任务"),
    ("breath of fire", "龙战士"),
    ("suikoden", "幻想水浒传"),
    ("wild arms", "荒野兵器"),
    ("xenogears", "异度装甲"),
    ("mega man", "洛克人"),
    ("ghouls n ghosts", "大魔界村", "魔界村"),
    ("strider", "出击飞龙"),
    ("darius", " Darius", "大流士"),
    ("gradius", "宇宙巡航机", "沙罗曼蛇"),
    ("parodius", "疯狂大射击", "Q版沙罗曼蛇"),
    ("king of monsters", "拳皇"),
    ("samurai spirits", "侍魂"),
    ("windjammers", "飞盘对决"),
    ("virtua fighter", "VR战士", "VR快打"),
    ("shenmue", "莎木"),
    ("jet set radio", "街头涂鸦"),
    ("skies of arcadia", "永恒的阿卡迪亚"),
    ("sonic adventure", "索尼克大冒险"),
    ("power stone", "能量石"),
    ("biohazard code veronica", "维罗妮卡"),
    ("langrisser", "梦幻模拟战"),
    ("sega rally", "世嘉拉力"),
    ("out run", "outrun", "太空哈利"),
    ("after burner", "冲破火网"),
    ("fantasy zone", "幻想空间"),
    ("alex kidd", "阿历克斯", "ALEX"),
    ("wonder boy", "神奇男孩", "冒险岛"),
    ("bomberman", "炸弹人"),
    ("adventure island", "冒险岛", "高桥名人的冒险岛"),
    ("mitsume ga tooru", "三目童子"),
    ("kage", "影子传说", "影之传说"),
    ("river city ransom", "热血物语", "热血系列", "热血"),
    ("kunio", "热血"),
    ("super chinese", "超级中国人"),
    ("sangokushi", "三国志"),
    ("sangokushi ii", "三国志2", "三国志II", "吞食天地"),
    ("destiny of an emperor", "吞食天地"),
    ("metal max", "重装机兵"),
    ("fengshenbang", "封神榜"),
    ("jingke", "荆轲新传"),
    ("hero legend", "英雄传说"),
    ("legend of heroes", "英雄传说"),
    ("ys", "伊苏"),
    ("zoids", "机兽", "索斯机械兽"),
    ("medabots", "徽章战士"),
    ("rockman exe", "洛克人EXE"),
    ("mega man battle network", "洛克人EXE"),
    ("boktai", "我们的太阳"),
    ("mother", "地球冒险", "母亲"),
    ("earthbound", "地球冒险"),
    ("star fox", "星际火狐"),
    ("f-zero", "F-ZERO", "零式赛车"),
    ("pilotwings", "飞行俱乐部"),
    ("super metroid", "超级银河战士"),
    ("super mario", "超级马里奥", "超级玛丽", "超级马力欧"),
    ("mario bros", "马里奥兄弟", "玛丽兄弟"),
    ("dr mario", "马里奥医生", "玛丽医生"),
    ("yoshi", "耀西"),
    ("donkey kong country", "超级大金刚", "大金刚国度"),
    ("killer instinct", "杀手本能"),
    ("mortal kombat", "真人快打"),
    ("tekken", "铁拳"),
    ("soulcalibur", "灵魂能力", "刀魂"),
    ("virtua tennis", "VR网球"),
    ("crazy taxi", "疯狂出租车"),
    ("house of the dead", "死亡之屋"),
    ("daytona", "梦游美国", "DAYTONA"),
    ("sega bass fishing", "世嘉钓鱼"),
    ("space channel 5", "太空频道5"),
    ("rez", "Rez"),
    ("metropolis street racer", "大都市赛车"),
    ("headhunter", "猎头者"),
    ("grandia ii", "格兰蒂亚2"),
    ("skies of arcadia", "永恒的阿卡迪亚"),
    ("ikaruga", "斑鸠"),
    ("mars matrix", "火星矩阵"),
    ("gunbird", "武装飞鸟"),
    ("strikers 1945", "打击者1945", "1945"),
    ("dragon blaze", "龙之光辉"),
    ("cyberbots", "电脑战机"),
    ("border down", "边界下潜"),
    ("zero gunner", "零式枪手"),
    ("psychic force", "精神力"),
    ("gigawing", "翼神"),
    ("power stone", "能量石"),
    ("project justice", "燃烧私立学园"),
    ("capcom vs snk", "卡普空对SNK", "CVS"),
    ("snk vs capcom", "SNK对卡普空", "SVC"),
    ("marvel vs capcom", "漫威对卡普空"),
    ("x-men", "X战警"),
    ("dungeons dragons", "龙与地下城"),
    ("alien vs predator", "异形大战铁血战士"),
    ("dungeon magic", "光明骑士"),
    ("golden axe the revenge", "战斧"),
    ("light bringer", "光明使者"),
    ("gauntlet", "圣铠传说"),
    ("rampage", "狂暴"),
    ("paperboy", "报童"),
    ("joust", "决斗"),
    ("pitfall", "陷阱"),
    ("adventure", "冒险"),
    ("space invaders", "太空侵略者", "小蜜蜂"),
    ("galaga", "大蜜蜂"),
    ("dig dug", "打气人", "挖地雷"),
    ("pole position", "杆位"),
    ("outlaw", "亡命之徒"),
    ("asteroids", "小行星"),
    ("centipede", "蜈蚣"),
    ("missile command", "导弹指挥官"),
    ("combat", "坦克大战"),
    ("battle city", "坦克大战"),
    ("tank", "坦克"),
]


def expand_query(q):
    """Expand a query into related search terms using alias groups."""
    ql = q.strip().lower()
    if not ql:
        return []
    terms = [q.strip()]
    compact = ql.replace(" ", "")
    for group in ALIAS_GROUPS:
        hit = False
        for t in group:
            tl = t.lower().strip()
            if not tl:
                continue
            if tl in ql or (len(tl) >= 3 and tl.replace(" ", "") in compact):
                hit = True
                break
        if hit:
            for t in group:
                t = t.strip()
                if t and t.lower() not in {x.lower() for x in terms}:
                    terms.append(t)
    return terms[:14]
