# -*- coding: utf-8 -*-
"""本地 Windows 游戏 / Steam 游戏 / 串流游戏 的识别、同步、元数据抓取与进程辅助。"""
import concurrent.futures
import ctypes
import hashlib
import json
import os
import re
import subprocess
import threading
import time
import urllib.request
try:
    from ctypes import wintypes as wt
except Exception:  # Linux / macOS
    wt = None
from datetime import datetime
from pathlib import Path

from config import DATA_DIR, load_settings, get_logger, get_rom_roots
from catalog import PLATFORM_ORDER
import platform_support as ps
from platform_support import IS_WINDOWS

try:
    from pypinyin import lazy_pinyin, Style
except Exception:  # pragma: no cover
    lazy_pinyin = None

STEAM_COVERS_DIR = DATA_DIR / "covers" / "steam"
CREATE_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) RetroXWin/1.0"


# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------
def _py_fields(title):
    if lazy_pinyin is None:
        low = title.lower()
        return re.sub(r"\s+", "", low), re.sub(r"[^0-9a-z]+", "", low)
    try:
        py = re.sub(r"\s+", "", "".join(lazy_pinyin(title, style=Style.NORMAL))).lower()
        ini = re.sub(r"[^0-9a-z]+", "", "".join(lazy_pinyin(title, style=Style.FIRST_LETTER)).lower())
        return py, ini
    except Exception:
        low = title.lower()
        return re.sub(r"\s+", "", low), re.sub(r"[^0-9a-z]+", "", low)


def _norm(path):
    return os.path.normcase(os.path.abspath(path))


def _strip_html(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = text.replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">")
    return re.sub(r"\s+", " ", text).strip()


def _http_get(url, timeout=10, max_bytes=6 * 1024 * 1024):
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(max_bytes)
        return resp.status, resp.headers.get("Content-Type", ""), data


# ---------------------------------------------------------------------------
# 进程枚举（Toolhelp32 + QueryFullProcessImageNameW，无第三方依赖）
# ---------------------------------------------------------------------------
if wt is not None:
    class _PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wt.DWORD),
            ("cntUsage", wt.DWORD),
            ("th32ProcessID", wt.DWORD),
            ("th32DefaultHeapID", ctypes.c_void_p),
            ("th32ModuleID", wt.DWORD),
            ("cntThreads", wt.DWORD),
            ("th32ParentProcessID", wt.DWORD),
            ("pcPriClassBase", wt.LONG),
            ("dwFlags", wt.DWORD),
            ("szExeFile", wt.WCHAR * 260),
        ]
else:
    _PROCESSENTRY32W = None


def iter_processes():
    """返回 [(pid, exe_path_lower)]，无权限访问的进程会被跳过。"""
    if not IS_WINDOWS:
        return ps.iter_processes_posix()
    out = []
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
        k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
        k32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
        k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
        k32.OpenProcess.restype = wt.HANDLE
        k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        k32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
        k32.CloseHandle.argtypes = [wt.HANDLE]
        snap = k32.CreateToolhelp32Snapshot(0x2, 0)
        if not snap or snap == wt.HANDLE(-1).value:
            return out
        try:
            entry = _PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
            ok = k32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                pid = entry.th32ProcessID
                if pid:
                    h = k32.OpenProcess(0x1000, False, pid)
                    if h:
                        try:
                            buf = ctypes.create_unicode_buffer(1024)
                            size = wt.DWORD(1024)
                            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                                out.append((int(pid), buf.value.lower()))
                        finally:
                            k32.CloseHandle(h)
                ok = k32.Process32NextW(snap, ctypes.byref(entry))
        finally:
            k32.CloseHandle(snap)
    except Exception:
        pass
    return out


def _process_creation_time(pid):
    """返回进程创建时间（Unix 秒），失败返回 0.0。"""
    if not IS_WINDOWS:
        return ps.process_creation_time_posix(pid)
    try:
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.restype = wt.HANDLE
        k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        k32.GetProcessTimes.argtypes = [
            wt.HANDLE, ctypes.POINTER(wt.FILETIME), ctypes.POINTER(wt.FILETIME),
            ctypes.POINTER(wt.FILETIME), ctypes.POINTER(wt.FILETIME),
        ]
        k32.CloseHandle.argtypes = [wt.HANDLE]
        h = k32.OpenProcess(0x1000, False, int(pid))
        if not h:
            return 0.0
        try:
            ct = wt.FILETIME()
            et = wt.FILETIME()
            kt = wt.FILETIME()
            ut = wt.FILETIME()
            if not k32.GetProcessTimes(h, ctypes.byref(ct), ctypes.byref(et), ctypes.byref(kt), ctypes.byref(ut)):
                return 0.0
            val = (ct.dwHighDateTime << 32) | ct.dwLowDateTime
            return val / 1e7 - 11644473600.0
        finally:
            k32.CloseHandle(h)
    except Exception:
        return 0.0


def find_processes_under(path_prefix, since_ts=0):
    """返回 exe 位于 path_prefix 目录下的所有进程 pid。

    since_ts > 0 时只返回创建时间不早于该时间（允许 2 秒误差）的进程，
    用于识别本次启动后由引导器拉起的新游戏进程。
    """
    if not path_prefix:
        return []
    sep = "\\" if IS_WINDOWS else "/"
    prefix = _norm(path_prefix).rstrip(sep) + sep
    out = []
    for pid, exe in iter_processes():
        if not exe.startswith(prefix):
            continue
        if since_ts:
            ct = _process_creation_time(pid)
            if ct and ct < since_ts - 2.0:
                continue
        out.append(pid)
    return out


def taskkill_tree(pid, force=False, timeout=8):
    if not IS_WINDOWS:
        ps.kill_process_group(pid, force=force, timeout=timeout)
        return
    args = ["taskkill", "/PID", str(pid), "/T"] + (["/F"] if force else [])
    try:
        subprocess.run(args, capture_output=True, timeout=timeout, creationflags=CREATE_NO_WINDOW)
    except Exception:
        pass


def resolve_shortcut(lnk_path):
    """解析 .lnk 快捷方式，返回 (target, args, cwd)；失败返回 (None, '', '')。"""
    if not IS_WINDOWS:
        # Linux: 解析 .desktop 桌面入口（Exec= 行）
        try:
            p = Path(lnk_path)
            if p.suffix.lower() != ".desktop" or not p.is_file():
                return None, "", ""
            import shutil as _sh
            exec_line = ""
            for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                if ln.strip().startswith("Exec="):
                    exec_line = ln.strip()[5:].strip()
                    break
            if not exec_line:
                return None, "", ""
            import shlex as _shlex
            try:
                parts = [x for x in _shlex.split(exec_line) if not x.startswith("%")]
            except Exception:
                parts = exec_line.split()
            if not parts:
                return None, "", ""
            prog = parts[0]
            target = _sh.which(prog) or (prog if os.path.isfile(prog) else None)
            if target and os.path.exists(target):
                return target, " ".join(parts[1:]), str(p.parent)
        except Exception:
            pass
        return None, "", ""
    esc = str(lnk_path).replace("'", "''")
    script = (
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
        f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{esc}');"
        "Write-Output $s.TargetPath; Write-Output $s.Arguments; Write-Output $s.WorkingDirectory"
    )
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", script],
                           capture_output=True, timeout=20, creationflags=CREATE_NO_WINDOW)
        lines = r.stdout.decode("utf-8", errors="replace").splitlines()
        target = lines[0].strip() if len(lines) > 0 else ""
        args = lines[1].strip() if len(lines) > 1 else ""
        cwd = lines[2].strip() if len(lines) > 2 else ""
        if target and os.path.exists(target):
            return target, args, cwd
    except Exception:
        pass
    return None, "", ""


_PICK_LOCK = threading.Lock()

# 系统选择框脚本前缀：显示一个真实存在、置顶且不可见的 owner 窗体，并定时把对话框强制提到最前，
# 避免新起的 PowerShell 进程受 Windows 前台激活限制导致对话框被应用窗口挡住。
_PICK_PS_PRELUDE = r'''
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public class RetroXPickWin {
  public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr lParam);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetClassName(IntPtr hWnd, StringBuilder sb, int max);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr after, int x, int y, int cx, int cy, uint flags);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int cmd);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
  [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint a, uint b, bool attach);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);
  public static IntPtr FindDialog(uint pid) {
    IntPtr found = IntPtr.Zero;
    EnumWindows((h, l) => {
      uint p; GetWindowThreadProcessId(h, out p);
      if (p != pid || !IsWindowVisible(h)) return true;
      StringBuilder sb = new StringBuilder(64);
      GetClassName(h, sb, 64);
      if (sb.ToString() == "#32770") { found = h; return false; }
      return true;
    }, IntPtr.Zero);
    return found;
  }
  public static void ForceFront(IntPtr h) {
    if (h == IntPtr.Zero) return;
    ShowWindow(h, 5);
    SetWindowPos(h, new IntPtr(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040);
    uint fgPid;
    uint fgThread = GetWindowThreadProcessId(GetForegroundWindow(), out fgPid);
    uint cur = GetCurrentThreadId();
    if (fgThread != 0 && fgThread != cur) AttachThreadInput(cur, fgThread, true);
    BringWindowToTop(h);
    // 模拟一次 Alt 键松开，解除 Windows 对 SetForegroundWindow 的前台锁定
    keybd_event(0x12, 0, 0, UIntPtr.Zero);
    keybd_event(0x12, 0, 0x0002, UIntPtr.Zero);
    SetForegroundWindow(h);
    if (fgThread != 0 && fgThread != cur) AttachThreadInput(cur, fgThread, false);
  }
}
[ComImport, Guid("DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7")] class RetroXFileOpenDialogCoClass {}
[ComImport, Guid("42f85136-db7e-439c-85f1-e4075d135fc8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IRetroXFileDialog {
  [PreserveSig] int Show(IntPtr hwndOwner);
  void SetFileTypes(uint cFileTypes, IntPtr rgFilterSpec);
  void SetFileTypeIndex(uint iFileType);
  void GetFileTypeIndex(out uint piFileType);
  void Advise(IntPtr pfde, out uint pdwCookie);
  void Unadvise(uint dwCookie);
  void SetOptions(uint fos);
  void GetOptions(out uint pfos);
  void SetDefaultFolder(IRetroXShellItem psi);
  void SetFolder(IRetroXShellItem psi);
  void GetFolder(out IRetroXShellItem ppsi);
  void GetCurrentSelection(out IRetroXShellItem ppsi);
  void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string pszName);
  void GetFileName([MarshalAs(UnmanagedType.LPWStr)] out string pszName);
  void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string pszTitle);
  void SetOkButtonLabel([MarshalAs(UnmanagedType.LPWStr)] string pszText);
  void SetFileNameLabel([MarshalAs(UnmanagedType.LPWStr)] string pszLabel);
  void GetResult(out IRetroXShellItem ppsi);
  void AddPlace(IRetroXShellItem psi, int fdap);
  void SetDefaultExtension([MarshalAs(UnmanagedType.LPWStr)] string pszDefaultExtension);
  void Close(int hr);
  void SetClientGuid(ref Guid guid);
  void ClearClientData();
  void SetFilter(IntPtr pFilter);
}
[ComImport, Guid("43826d1e-e718-42ee-bc55-a1e261c37bfe"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IRetroXShellItem {
  void BindToHandler(IntPtr pbc, ref Guid bhid, ref Guid riid, out IntPtr ppv);
  void GetParent(out IRetroXShellItem ppsi);
  void GetDisplayName(uint sigdnName, [MarshalAs(UnmanagedType.LPWStr)] out string ppszName);
  void GetAttributes(uint sfgaoMask, out uint psfgaoAttribs);
  void Compare(IRetroXShellItem psi, uint hint, out int piOrder);
}
public static class RetroXFolderPicker {
  // 使用系统现代“选择文件夹”对话框（带地址栏与快速访问）；失败返回 null 以便回退
  public static string Pick(IntPtr owner, string title) {
    try {
      IRetroXFileDialog dlg = (IRetroXFileDialog)new RetroXFileOpenDialogCoClass();
      uint opts; dlg.GetOptions(out opts);
      dlg.SetOptions(opts | 0x20u | 0x40u | 0x800u | 0x8u);
      if (!string.IsNullOrEmpty(title)) dlg.SetTitle(title);
      if (dlg.Show(owner) != 0) return "";
      IRetroXShellItem item; dlg.GetResult(out item);
      string path; item.GetDisplayName(0x80058000u, out path);
      return path ?? "";
    } catch { return null; }
  }
}
"@
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$script:pickParentPid = __PARENT_PID__
$owner = New-Object System.Windows.Forms.Form
$owner.TopMost = $true
$owner.ShowInTaskbar = $false
$owner.FormBorderStyle = 'None'
$owner.StartPosition = 'Manual'
$owner.Size = New-Object System.Drawing.Size(1, 1)
$owner.Location = New-Object System.Drawing.Point(-32000, -32000)
$owner.Show()
$owner.Activate()
$script:pickTries = 0
$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 150
$timer.Add_Tick({
  $script:pickTries = $script:pickTries + 1
  $h = [RetroXPickWin]::FindDialog([uint32]$PID)
  if ($h -ne [IntPtr]::Zero) {
    if ($script:pickTries -le 6) { [RetroXPickWin]::ForceFront($h) }
    # 应用已退出（选择框变成孤儿窗口）时自动关闭，避免残留窗口挡住后续操作
    if ($script:pickTries -gt 6 -and $script:pickParentPid -gt 0 -and -not (Get-Process -Id $script:pickParentPid -ErrorAction SilentlyContinue)) {
      $timer.Stop()
      [RetroXPickWin]::PostMessage($h, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero) | Out-Null
    }
  } elseif ($script:pickTries -ge 60) {
    $timer.Stop()
  }
})
'''


def pick_path(mode="file", title="选择"):
    """调用系统原生文件/文件夹选择对话框。

    返回选中的路径；用户取消返回 ''；已有选择框在等待时返回 None。
    """
    if not _PICK_LOCK.acquire(blocking=False):
        return None
    try:
        if not IS_WINDOWS:
            return ps.pick_path(mode, title)
        return _run_pick_dialog(mode, title)
    finally:
        _PICK_LOCK.release()


def _run_pick_dialog(mode, title):
    title = re.sub(r'["$`]', " ", title or "选择")
    if mode == "folder":
        body = f'''
$timer.Start()
$r = [RetroXFolderPicker]::Pick($owner.Handle, "{title}")
$timer.Stop()
$owner.Close()
if ($null -eq $r) {{
  $d = New-Object System.Windows.Forms.FolderBrowserDialog
  $d.Description = "{title}"
  $d.ShowNewFolderButton = $false
  if ($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {{ Write-Output $d.SelectedPath }}
}} elseif ($r -ne "") {{
  Write-Output $r
}}
'''
    else:
        flt = ("图片 (*.jpg;*.jpeg;*.png;*.webp;*.bmp;*.gif)|*.jpg;*.jpeg;*.png;*.webp;*.bmp;*.gif|所有文件 (*.*)|*.*"
               if mode == "image" else
               "程序 (*.exe;*.lnk;*.bat;*.cmd)|*.exe;*.lnk;*.bat;*.cmd|所有文件 (*.*)|*.*")
        body = f'''
$d = New-Object System.Windows.Forms.OpenFileDialog
$d.Title = "{title}"
$d.Filter = "{flt}"
$d.Multiselect = $false
$d.RestoreDirectory = $true
$timer.Start()
$r = $d.ShowDialog($owner)
$timer.Stop()
$owner.Close()
if ($r -eq [System.Windows.Forms.DialogResult]::OK) {{ Write-Output $d.FileName }}
'''
    script = _PICK_PS_PRELUDE.replace("__PARENT_PID__", str(os.getpid())) + body
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", script],
                           capture_output=True, timeout=300, creationflags=CREATE_NO_WINDOW)
        out = r.stdout.decode("utf-8", errors="replace").strip()
        return out.splitlines()[0].strip() if out else ""
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# Steam 检测与解析
# ---------------------------------------------------------------------------
def detect_steam_dir(settings=None):
    if not IS_WINDOWS:
        return ""
    settings = settings or {}
    cands = []
    manual = (settings.get("steam_dir") or "").strip()
    if manual:
        cands.append(manual)
    try:
        import winreg
        for root, key in [
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam"),
        ]:
            try:
                with winreg.OpenKey(root, key) as k:
                    for val in ("SteamPath", "InstallPath"):
                        try:
                            v = winreg.QueryValueEx(k, val)[0]
                            if v:
                                cands.append(str(v))
                        except OSError:
                            pass
            except OSError:
                pass
    except Exception:
        pass
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if base:
            cands.append(os.path.join(base, "Steam"))
    for d in cands:
        d = d.replace("/", "\\").rstrip("\\")
        if os.path.isfile(os.path.join(d, "steam.exe")):
            return d
    # 用户手动指定的目录（即使没有 steam.exe，也允许识别其中的 steamapps 库）
    for d in cands:
        d = d.replace("/", "\\").rstrip("\\")
        if os.path.isdir(os.path.join(d, "steamapps")):
            return d
    return ""


def _steam_libraries(steam_dir):
    libs = []
    root = Path(steam_dir)
    if (root / "steamapps").is_dir():
        libs.append(root)
    vdf = root / "steamapps" / "libraryfolders.vdf"
    if vdf.is_file():
        try:
            text = vdf.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            text = ""
        for m in re.finditer(r'"(?:path|\d+)"\s+"([^"]+)"', text):
            raw = m.group(1).replace("\\\\", "\\")
            pp = Path(raw)
            try:
                if not (pp.is_dir() and (pp / "steamapps").is_dir()):
                    continue
            except OSError:
                continue
            if all(os.path.normcase(str(x)) != os.path.normcase(str(pp)) for x in libs):
                libs.append(pp)
    return libs


def _parse_acf(text):
    out = {}
    for m in re.finditer(r'"([^"]+)"\s+"([^"]*)"', text):
        out[m.group(1).lower()] = m.group(2)
    return out


def _skip_steam_name(name):
    low = name.lower()
    if low.startswith(("steamworks common redistributables", "steam linux runtime", "proton ", "steamvr", "steam controller")):
        return True
    return False


def scan_steam_games(steam_dir):
    """解析 steamapps/appmanifest_*.acf，返回已安装的 Steam 游戏列表。"""
    games = []
    seen = set()
    if not steam_dir:
        return games
    for lib in _steam_libraries(steam_dir):
        sa = lib / "steamapps"
        try:
            manifests = list(sa.glob("appmanifest_*.acf"))
        except OSError:
            continue
        for mf in manifests:
            try:
                info = _parse_acf(mf.read_text(encoding="utf-8", errors="ignore"))
            except OSError:
                continue
            appid = (info.get("appid") or re.sub(r"\D", "", mf.stem) or "").strip()
            name = (info.get("name") or "").strip()
            if not appid or not name or appid in seen or _skip_steam_name(name):
                continue
            installdir = (info.get("installdir") or "").strip()
            install_path = str(sa / "common" / installdir) if installdir else ""
            if installdir and not os.path.isdir(install_path):
                continue  # 已记录清单但文件未安装
            try:
                size = int(info.get("sizeofdisk") or 0)
            except Exception:
                size = 0
            try:
                mtime = float(info.get("lastupdated") or 0)
            except Exception:
                mtime = 0
            seen.add(appid)
            games.append({"appid": appid, "name": name, "install_dir": install_path,
                          "size": size, "mtime": mtime})
    games.sort(key=lambda g: g["name"].lower())
    return games


def steam_exe_path(steam_dir):
    if not steam_dir or not IS_WINDOWS:
        return ""
    exe = os.path.join(steam_dir, "steam.exe")
    return exe if os.path.isfile(exe) else ""


# ---------------------------------------------------------------------------
# 本地 Windows 游戏扫描
# ---------------------------------------------------------------------------
_BAD_EXE_STARTS = (
    "unins", "uninstall", "setup", "install", "config", "doconfig", "crash", "updater", "update",
    "vcredist", "dxsetup", "redist", "dotnet", "oalinst", "notification", "service", "easyanticheat",
    "eac_", "battleye", "launcher_helper", "report",
)
_BAD_EXE_PARTS = ("crashreport", "crashhandler", "uninstall", "vcredist", "redistributable", "easyanticheat", "battleye")
_SKIP_DIR_NAMES = {"_commonredist", "redist", "redistributables", "__pycache__", "support", "docs", "tools", "dx", "dotnet"}


def _is_bad_exe(stem):
    low = stem.lower()
    if low.startswith(_BAD_EXE_STARTS):
        return True
    return any(p in low for p in _BAD_EXE_PARTS)


def _pick_main_exe(folder):
    try:
        files = [f for f in Path(folder).iterdir()
                 if f.is_file() and f.suffix.lower() in (".exe", ".bat", ".cmd")]
    except OSError:
        return None
    cands = [f for f in files if not _is_bad_exe(f.stem)]
    if not cands:
        return None
    folder_name = Path(folder).name.lower()
    for f in cands:
        if f.stem.lower() == folder_name:
            return f
    def _size(f):
        try:
            return f.stat().st_size
        except OSError:
            return 0
    cands.sort(key=_size, reverse=True)
    return cands[0]


def _clean_win_title(name):
    s = re.sub(r"[_]+", " ", name or "").strip()
    s = re.sub(r"\s+", " ", s)
    return s or name or "Windows 游戏"


def _scan_win_dir(dir_path):
    """扫描一个 Windows 游戏目录，返回 [{title, exe, args, cwd}]。"""
    out = []
    root = Path(dir_path)
    if not root.is_dir():
        return out
    # 1) 顶层可执行文件 / 快捷方式 → 每个视为独立游戏
    try:
        top_files = [f for f in root.iterdir() if f.is_file()]
    except OSError:
        top_files = []
    top_exes = []
    for f in top_files:
        ext = f.suffix.lower()
        if ext in (".exe", ".bat", ".cmd"):
            if not _is_bad_exe(f.stem):
                top_exes.append({"title": _clean_win_title(f.stem), "exe": str(f), "args": "", "cwd": str(root)})
        elif ext == ".lnk":
            target, args, cwd = resolve_shortcut(f)
            if target and os.path.isfile(target):
                out.append({"title": _clean_win_title(f.stem), "exe": target, "args": args, "cwd": cwd or str(Path(target).parent)})
    if len(top_exes) == 1 and not out:
        out.extend(top_exes)
    elif len(top_exes) > 1:
        # 多个顶层 exe：若存在与目录同名的 exe 则只收它，否则全部收录
        named = [e for e in top_exes if Path(e["exe"]).stem.lower() == root.name.lower()]
        out.extend(named if named else top_exes)
    # 2) 一级子目录：每个子目录视为一个游戏
    try:
        subdirs = [d for d in root.iterdir() if d.is_dir() and d.name.lower() not in _SKIP_DIR_NAMES and not d.name.startswith(".")]
    except OSError:
        subdirs = []
    for d in subdirs:
        main = _pick_main_exe(d)
        if main is None:
            # 兼容 目录/游戏名/bin/游戏.exe 等多层结构，最多向下找 3 层
            nested = _find_nested_games(d, 3)
            if len(nested) == 1:
                nested[0]["title"] = _clean_win_title(d.name)
            out.extend(nested)
            continue
        out.append({"title": _clean_win_title(d.name), "exe": str(main), "args": "", "cwd": str(d)})
    return out


def _find_nested_games(base, depth):
    """在 base 下最多向下搜索 depth 层目录，把包含可执行程序的子目录视为游戏。"""
    out = []
    try:
        subs = [x for x in base.iterdir() if x.is_dir() and x.name.lower() not in _SKIP_DIR_NAMES and not x.name.startswith(".")]
    except OSError:
        return out
    for x in subs:
        main = _pick_main_exe(x)
        if main is not None:
            out.append({"title": _clean_win_title(x.name), "exe": str(main), "args": "", "cwd": str(x)})
        elif depth > 1:
            out.extend(_find_nested_games(x, depth - 1))
    return out


def _ports_entries(settings):
    """从各个 ROM 目录的 ports 文件夹自动收录 Windows 原生移植游戏（如 CaveStory）。"""
    out = []
    seen = set()
    for root in get_rom_roots(settings):
        ports = Path(root) / "ports"
        if not ports.is_dir():
            continue
        for item in _scan_win_dir(ports):
            key = _norm(item.get("exe") or "")
            if key and key in seen:
                continue
            if key:
                seen.add(key)
            out.append(item)
    return out


def _collect_win_entries(settings):
    """汇总手动添加 + win_dirs 扫描 + ports 自动发现，按 exe 去重。"""
    entries = []
    seen = set()

    def _add(e, origin):
        exe = (e.get("exe") or "").strip()
        if not exe:
            return
        key = _norm(exe)
        if key in seen:
            # 手动条目优先：覆盖已有标题/参数
            if origin == "manual":
                for old in entries:
                    if _norm(old["exe"]) == key:
                        old["title"] = e.get("title") or old["title"]
                        old["args"] = e.get("args") if e.get("args") is not None else old["args"]
                        old["cwd"] = e.get("cwd") or old["cwd"]
            return
        seen.add(key)
        entries.append({
            "title": (e.get("title") or "").strip() or _clean_win_title(Path(exe).stem),
            "exe": exe,
            "args": e.get("args") or "",
            "cwd": e.get("cwd") or str(Path(exe).parent),
            "origin": origin,
        })

    for e in (settings.get("win_games") or []):
        if isinstance(e, dict):
            _add(e, "manual")
    for d in (settings.get("win_dirs") or []):
        if not d or not os.path.isdir(d):
            continue
        for e in _scan_win_dir(d):
            _add(e, "dir")
    for e in _ports_entries(settings):
        _add(e, "ports")
    return entries


# ---------------------------------------------------------------------------
# 记录构建
# ---------------------------------------------------------------------------
def _base_record(platform, source, title, path, **kw):
    title = title or "未命名游戏"
    py, ini = _py_fields(title)
    rec = {
        "path": path,
        "rel_path": kw.get("rel_path") or "",
        "folder": platform,
        "platform": platform,
        "collection": kw.get("collection") or "",
        "subcategory": "",
        "title": title,
        "raw_title": title,
        "filename": kw.get("filename") or "",
        "sort_title": py or title.lower(),
        "pinyin": py,
        "initials": ini,
        "size": int(kw.get("size") or 0),
        "mtime": float(kw.get("mtime") or 0),
        "ext": kw.get("ext") or "",
        "core": "",
        "core_fallback": "",
        "content_key": None,
        "is_dup": 0,
        "cover_path": kw.get("cover_path"),
        "video_path": None,
        "description": kw.get("description") or "",
        "rating": float(kw.get("rating") or 0),
        "release_date": kw.get("release_date") or "",
        "year": kw.get("year"),
        "developer": kw.get("developer") or "",
        "publisher": kw.get("publisher") or "",
        "genre": kw.get("genre") or "",
        "players": "",
        "tags": "[]",
        "added_at": datetime.now().isoformat(timespec="seconds"),
        "priority": 0,
        "platform_order": PLATFORM_ORDER.get(platform, 999),
        "meta_source": "external",
        "launch_exe": kw.get("launch_exe") or "",
        "launch_args": kw.get("launch_args") or "",
        "launch_cwd": kw.get("launch_cwd") or "",
        "steam_appid": kw.get("steam_appid"),
        "source": source,
    }
    return rec


def _win_record(e):
    exe = e["exe"]
    p = Path(exe)
    try:
        size = p.stat().st_size
        mtime = p.stat().st_mtime
    except OSError:
        size, mtime = 0, 0
    cover = None
    cover_file = DATA_DIR / "covers" / "win" / f"{hashlib.md5(_norm(exe).encode('utf-8')).hexdigest()[:12]}.jpg"
    if cover_file.is_file():
        cover = str(cover_file)
    return _base_record(
        "windows", "win", e["title"], exe,
        rel_path=exe, collection="本地程序", filename=p.name, ext=p.suffix.lower(),
        size=size, mtime=mtime, cover_path=cover,
        launch_exe=exe, launch_args=e.get("args") or "", launch_cwd=e.get("cwd") or str(p.parent),
    )


def _steam_record(g, cover_exists=False, prev_cover=None):
    appid = int(g["appid"]) if str(g["appid"]).isdigit() else None
    cover_file = STEAM_COVERS_DIR / f"{g['appid']}.jpg"
    cover = str(cover_file) if cover_file.is_file() else (prev_cover or None)
    return _base_record(
        "steam", "steam", g["name"], f"steam://{g['appid']}",
        rel_path=f"steamapps/common/{Path(g['install_dir']).name}" if g.get("install_dir") else f"steam/{g['appid']}",
        collection="Steam 库", filename=Path(g["install_dir"]).name if g.get("install_dir") else g["name"],
        ext="", size=g.get("size") or 0, mtime=g.get("mtime") or 0, cover_path=cover,
        launch_exe=g.get("install_dir") or "", steam_appid=appid,
    )


def _stream_record(e):
    sid = str(e.get("id") or hashlib.md5((e.get("title") or "").encode("utf-8")).hexdigest()[:10])
    cmd = (e.get("exe") or "").strip()
    cover = None
    if e.get("cover") and os.path.isfile(e["cover"]):
        cover = e["cover"]
    return _base_record(
        "stream", "stream", e.get("title") or "串流游戏", f"stream://{sid}",
        rel_path=cmd, collection="串流入口", filename=Path(cmd).name if "://" not in cmd else cmd,
        ext="", cover_path=cover, description=(e.get("desc") or "").strip(),
        launch_exe=cmd, launch_args=e.get("args") or "",
        launch_cwd=e.get("cwd") or "",
    )


# ---------------------------------------------------------------------------
# Steam 封面与简介抓取（后台线程，失败静默）
# ---------------------------------------------------------------------------
def ensure_steam_media_async(games, logger=None):
    """games: [{appid, name, need_cover, need_desc}]，后台抓取封面与中文简介。"""
    if not games:
        return
    if getattr(ensure_steam_media_async, "_running", False):
        return
    ensure_steam_media_async._running = True
    t = threading.Thread(target=_steam_media_worker, args=(list(games), logger or get_logger()), daemon=True, name="steam-media")
    t.start()


def _steam_media_worker(games, logger):
    try:
        STEAM_COVERS_DIR.mkdir(parents=True, exist_ok=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            list(ex.map(lambda g: _fetch_one_steam_media(g, logger), games))
    except Exception as e:
        logger.debug("steam media worker error: %s", e)
    finally:
        ensure_steam_media_async._running = False


def _fetch_one_steam_media(g, logger):
    appid = str(g["appid"])
    path = f"steam://{appid}"
    cover_file = STEAM_COVERS_DIR / f"{appid}.jpg"
    try:
        from db import get_conn
        if g.get("need_cover") and not cover_file.is_file():
            urls = [
                f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/library_600x900.jpg",
                f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/header.jpg",
            ]
            for url in urls:
                try:
                    status, ctype, data = _http_get(url, timeout=12, max_bytes=4 * 1024 * 1024)
                    if status == 200 and len(data) > 1500 and ("image" in ctype or data[:2] == b"\xff\xd8"):
                        tmp = cover_file.with_suffix(".tmp")
                        tmp.write_bytes(data)
                        os.replace(tmp, cover_file)
                        conn = get_conn()
                        try:
                            with conn:
                                conn.execute("UPDATE games SET cover_path=? WHERE path=? AND source='steam'", (str(cover_file), path))
                        finally:
                            conn.close()
                        break
                except Exception:
                    continue
        if g.get("need_desc"):
            url = f"https://store.steampowered.com/api/appdetails?appids={appid}&l=schinese&cc=cn"
            try:
                status, _, data = _http_get(url, timeout=10, max_bytes=2 * 1024 * 1024)
                if status == 200:
                    payload = json.loads(data.decode("utf-8", errors="ignore"))
                    entry = payload.get(appid) or {}
                    info = entry.get("data") if entry.get("success") else None
                    if isinstance(info, dict):
                        desc = _strip_html(info.get("short_description") or info.get("about_the_game") or "")
                        if len(desc) > 600:
                            desc = desc[:600].rstrip() + "…"
                        genres = " / ".join(x.get("description", "") for x in (info.get("genres") or [])[:2] if x.get("description"))
                        devs = ", ".join((info.get("developers") or [])[:3])
                        pubs = ", ".join((info.get("publishers") or [])[:3])
                        rel = (info.get("release_date") or {}).get("date") or ""
                        m_year = re.search(r"(19|20)\d{2}", rel)
                        year = int(m_year.group(0)) if m_year else None
                        score = ((info.get("metacritic") or {}).get("score")) or 0
                        try:
                            rating = round(min(5.0, float(score) / 20.0), 1) if score else 0.0
                        except Exception:
                            rating = 0.0
                        conn = get_conn()
                        try:
                            with conn:
                                conn.execute(
                                    "UPDATE games SET description=?, genre=?, developer=?, publisher=?, release_date=?, year=?, rating=? WHERE path=? AND source='steam'",
                                    (desc, genres, devs, pubs, rel, year, rating, path),
                                )
                        finally:
                            conn.close()
            except Exception as e:
                logger.debug("steam appdetails %s failed: %s", appid, e)
    except Exception as e:
        logger.debug("steam media %s failed: %s", appid, e)


# ---------------------------------------------------------------------------
# 同步外部游戏到数据库
# ---------------------------------------------------------------------------
EXT_COLS = [
    "path", "rel_path", "folder", "platform", "collection", "subcategory",
    "title", "raw_title", "filename", "sort_title", "pinyin", "initials",
    "size", "mtime", "ext", "core", "core_fallback", "content_key",
    "is_dup", "cover_path", "video_path", "description", "rating",
    "release_date", "year", "developer", "publisher", "genre", "players",
    "tags", "added_at", "priority", "platform_order", "meta_source",
    "launch_exe", "launch_args", "launch_cwd", "steam_appid", "source",
]
# 这些字段在重复同步时允许用库内已有值兜底（保留后台抓取的封面/简介）
_EXT_SOFT_COLS = {"cover_path", "description", "rating", "release_date", "year", "developer", "publisher", "genre"}


def sync_external(conn=None, settings=None, logger=None, fetch_media=True):
    """同步 Windows / Steam / 串流 外部游戏，返回 {win, steam, stream, steam_dir, games}。"""
    own_conn = conn is None
    if own_conn:
        from db import get_conn
        conn = get_conn()
    settings = settings or load_settings()
    logger = logger or get_logger()
    try:
        records = []
        if IS_WINDOWS:
            win_entries = _collect_win_entries(settings)
            for e in win_entries:
                records.append(_win_record(e))
            steam_dir = detect_steam_dir(settings)
            steam_games = scan_steam_games(steam_dir) if steam_dir else []
        else:
            # Linux 版：Windows 原生程序与 Steam 库扫描降级隐藏，仅保留串流/自定义启动器
            win_entries, steam_dir, steam_games = [], "", []
        prev = {}
        try:
            for row in conn.execute("SELECT path, cover_path, description FROM games WHERE source='steam'"):
                prev[row["path"]] = (row["cover_path"], row["description"])
        except Exception:
            prev = {}
        for g in steam_games:
            pc, pdesc = prev.get(f"steam://{g['appid']}", (None, None))
            records.append(_steam_record(g, prev_cover=pc))
        stream_entries = [e for e in (settings.get("stream_games") or []) if isinstance(e, dict)]
        for e in stream_entries:
            records.append(_stream_record(e))

        placeholders = ",".join("?" for _ in EXT_COLS)
        sets = []
        for c in EXT_COLS:
            if c in ("path", "added_at"):
                continue
            if c == "cover_path":
                sets.append("cover_path=COALESCE(excluded.cover_path, games.cover_path)")
            elif c == "rating":
                sets.append("rating=CASE WHEN excluded.rating>0 THEN excluded.rating ELSE games.rating END")
            elif c == "year":
                sets.append("year=COALESCE(excluded.year, games.year)")
            elif c in _EXT_SOFT_COLS:
                sets.append(f"{c}=CASE WHEN excluded.{c} IS NOT NULL AND excluded.{c}!='' THEN excluded.{c} ELSE games.{c} END")
            else:
                sets.append(f"{c}=excluded.{c}")
        sql = (f"INSERT INTO games ({','.join(EXT_COLS)}) VALUES ({placeholders}) "
               f"ON CONFLICT(path) DO UPDATE SET " + ",".join(sets))
        with conn:
            conn.execute("CREATE TEMP TABLE IF NOT EXISTS ext_seen (path TEXT PRIMARY KEY)")
            conn.execute("DELETE FROM ext_seen")
            for rec in records:
                conn.execute(sql, tuple(rec[c] for c in EXT_COLS))
                conn.execute("INSERT OR IGNORE INTO ext_seen(path) VALUES (?)", (rec["path"],))
            conn.execute(
                "DELETE FROM games WHERE source IN ('win','steam','stream') AND path NOT IN (SELECT path FROM ext_seen)"
            )
            conn.execute("DELETE FROM ext_seen")

        if fetch_media and settings.get("steam_cover", True) and steam_games:
            tasks = []
            for g in steam_games:
                pc, pdesc = prev.get(f"steam://{g['appid']}", (None, None))
                cover_file = STEAM_COVERS_DIR / f"{g['appid']}.jpg"
                need_cover = not cover_file.is_file()
                need_desc = not pdesc
                if need_cover or need_desc:
                    tasks.append({"appid": g["appid"], "need_cover": need_cover, "need_desc": need_desc})
            ensure_steam_media_async(tasks, logger)

        return {
            "ok": True,
            "win": len(win_entries),
            "steam": len(steam_games),
            "stream": len(stream_entries),
            "steam_dir": steam_dir,
            "steam_exe": bool(steam_exe_path(steam_dir)),
        }
    finally:
        if own_conn:
            conn.close()


# ---------------------------------------------------------------------------
# 手动添加 / 移除
# ---------------------------------------------------------------------------
def add_win_entry(path, title="", args="", cwd=""):
    """把一个文件/快捷方式/文件夹加入本地 Windows 游戏，返回 (ok, message, added_count)。"""
    if not IS_WINDOWS:
        return False, "当前系统不支持添加 Windows 原生程序，请使用「添加串流游戏」配置自定义启动程序", 0
    from config import save_settings
    settings = load_settings()
    path = (path or "").strip().strip('"')
    if not path or not os.path.exists(path):
        return False, "路径不存在，请检查后重试", 0
    p = Path(path)
    if p.is_dir():
        entries = _scan_win_dir(p)
        if not entries:
            return False, "该文件夹中没有找到可执行的游戏程序", 0
        if len(entries) == 1:
            e = entries[0]
            e["title"] = (title or "").strip() or e["title"]
            if args:
                e["args"] = args
            win_games = [x for x in (settings.get("win_games") or []) if isinstance(x, dict)]
            if not any(_norm(x.get("exe", "")) == _norm(e["exe"]) for x in win_games if x.get("exe")):
                win_games.append({"title": e["title"], "exe": e["exe"], "args": e.get("args") or "", "cwd": e.get("cwd") or ""})
                settings["win_games"] = win_games
                save_settings(settings)
            return True, f"已添加《{e['title']}》", 1
        # 多个子目录游戏 → 作为扫描目录
        win_dirs = [x for x in (settings.get("win_dirs") or []) if x]
        if all(_norm(x) != _norm(str(p)) for x in win_dirs):
            win_dirs.append(str(p))
            settings["win_dirs"] = win_dirs
            save_settings(settings)
        return True, f"已添加游戏目录，共发现 {len(entries)} 款游戏", len(entries)

    exe = str(p)
    extra_args = args or ""
    use_cwd = cwd or str(p.parent)
    if p.suffix.lower() == ".lnk":
        target, sargs, scwd = resolve_shortcut(p)
        if not target:
            return False, "无法解析该快捷方式的目标程序", 0
        exe = target
        extra_args = extra_args or sargs
        use_cwd = cwd or scwd or str(Path(target).parent)
    if p.suffix.lower() not in (".exe", ".bat", ".cmd", ".lnk"):
        return False, "仅支持 .exe / .lnk / .bat / .cmd 程序", 0
    display = (title or "").strip() or _clean_win_title(p.stem)
    win_games = [x for x in (settings.get("win_games") or []) if isinstance(x, dict)]
    for x in win_games:
        if x.get("exe") and _norm(x["exe"]) == _norm(exe):
            x["title"] = display
            x["args"] = extra_args
            x["cwd"] = use_cwd
            settings["win_games"] = win_games
            save_settings(settings)
            return True, f"已更新《{display}》", 1
    win_games.append({"title": display, "exe": exe, "args": extra_args, "cwd": use_cwd})
    settings["win_games"] = win_games
    save_settings(settings)
    return True, f"已添加《{display}》", 1


def add_stream_entry(title, exe, args="", desc="", cover=""):
    from config import save_settings
    title = (title or "").strip()
    exe = (exe or "").strip().strip('"')
    if not title:
        return False, "请填写串流游戏名称", None
    if not exe:
        return False, "请填写启动程序或串流 URL", None
    if "://" not in exe and not os.path.exists(exe):
        return False, "启动程序不存在，请检查路径（或填写 steam:// 等 URL）", None
    settings = load_settings()
    stream_games = [x for x in (settings.get("stream_games") or []) if isinstance(x, dict)]
    sid = "s" + str(int(time.time() * 1000))
    entry = {"id": sid, "title": title, "exe": exe, "args": (args or "").strip(), "desc": (desc or "").strip(), "cover": (cover or "").strip()}
    stream_games.append(entry)
    settings["stream_games"] = stream_games
    save_settings(settings)
    return True, f"已添加串流游戏《{title}》", entry


def remove_external(game_row):
    """按数据库行移除手动条目；Steam 游戏不允许从库中删除（请卸载或刷新）。返回 (ok, message)。"""
    from config import save_settings
    source = game_row["source"] if "source" in game_row.keys() else ""
    settings = load_settings()
    if source == "win":
        exe = game_row["launch_exe"] or game_row["path"]
        win_games = [x for x in (settings.get("win_games") or []) if isinstance(x, dict)]
        new_list = [x for x in win_games if _norm(x.get("exe", "")) != _norm(exe)]
        settings["win_games"] = new_list
        save_settings(settings)
        # 如果来自 win_dirs/ports，则本次删除不会持久（重扫会回来）；直接删库记录
        return True, "已移出游戏库（如来自扫描目录，重新扫描会再次出现）"
    if source == "stream":
        sid = game_row["path"].replace("stream://", "")
        stream_games = [x for x in (settings.get("stream_games") or []) if isinstance(x, dict)]
        settings["stream_games"] = [x for x in stream_games if str(x.get("id")) != sid]
        save_settings(settings)
        return True, "已删除串流游戏"
    return False, "Steam 游戏由本机 Steam 库自动管理，无法手动删除"
