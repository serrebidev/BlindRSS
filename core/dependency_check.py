# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

import subprocess
import sys
import importlib.metadata
import shutil
import platform
import os
import ntpath
import glob
import hashlib
import ctypes
import re
import time
import tempfile
import threading
import zipfile
from pathlib import Path

try:
    import winreg
except Exception:
    winreg = None

from core.config import is_windows_installed_build

def _dependency_log_path():
    temp_dir = os.environ.get("TEMP", os.environ.get("TMP", tempfile.gettempdir()))
    return os.path.join(temp_dir, "blindrss_dep_check.log")

def get_dependency_log_path():
    return _dependency_log_path()

def _log(msg):
    """Write to a persistent log file in temp dir for user diagnostics."""
    try:
        t = time.strftime("%Y-%m-%d %H:%M:%S")
        log_path = _dependency_log_path()
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"[{t}] {msg}\n")
    except:
        pass

def _get_startup_info():
    """Helper to get a hidden startup info object for Windows."""
    if platform.system().lower() != "windows":
        return None
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0 # SW_HIDE
    return si

def _run_quiet(cmd, timeout=900):
    """Run command and log output to persistent log file."""
    _log(f"Running command: {' '.join(cmd)}")
    creationflags = 0
    if platform.system().lower() == "windows":
        creationflags = 0x08000000 # CREATE_NO_WINDOW
    
    out_file = tempfile.TemporaryFile(mode='w+')
    try:
        res = subprocess.run(
            cmd,
            stdout=out_file,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
            creationflags=creationflags,
            startupinfo=_get_startup_info(),
            check=False,
            text=True,
            encoding='utf-8', 
            errors='replace'
        )
        out_file.seek(0)
        output = out_file.read()
        if output.strip():
            _log(f"Output:\n{output}")
            
        if res.returncode != 0:
            _log(f"Command failed with rc={res.returncode}")
        return res.returncode
    except Exception as e:
        _log(f"Command execution failed: {e}")
        return None
    finally:
        out_file.close()

def _normalize_path_entry(path):
    if not path:
        return ""
    try:
        expanded = os.path.expandvars(str(path)).strip().strip('"')
        return os.path.normcase(os.path.abspath(expanded))
    except Exception:
        return str(path).strip().strip('"').lower()

def _add_bin_to_process_path(bin_dir):
    if not bin_dir:
        return
    try:
        bin_dir = os.path.abspath(bin_dir)
    except Exception:
        return
    current = os.environ.get("PATH", "")
    parts = [p.strip().strip('"') for p in current.split(os.pathsep) if p.strip()]
    norm_parts = [_normalize_path_entry(p) for p in parts]
    norm_bin = _normalize_path_entry(bin_dir)
    if norm_bin in norm_parts:
        return
    os.environ["PATH"] = os.pathsep.join([bin_dir] + parts)

def _broadcast_env_change():
    if platform.system().lower() != "windows":
        return
    try:
        hwnd_broadcast = 0xFFFF
        wm_settingchange = 0x001A
        smto_abortifhung = 0x0002
        result = ctypes.c_ulong()
        ctypes.windll.user32.SendMessageTimeoutW(
            hwnd_broadcast,
            wm_settingchange,
            0,
            "Environment",
            smto_abortifhung,
            5000,
            ctypes.byref(result),
        )
    except Exception as e:
        _log(f"Failed to broadcast env change: {e}")


def _runtime_search_roots():
    roots = []
    if getattr(sys, "frozen", False):
        try:
            exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        except Exception:
            exe_dir = ""
        if exe_dir:
            roots.append(exe_dir)
            if platform.system().lower() == "darwin":
                roots.append(os.path.join(os.path.dirname(exe_dir), "Frameworks"))
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            roots.append(meipass)
    else:
        roots.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

    unique = []
    seen = set()
    for root in roots:
        if not root:
            continue
        norm = _normalize_path_entry(root)
        if norm in seen:
            continue
        seen.add(norm)
        unique.append(root)
    return unique


def _candidate_vlc_lib_paths():
    system_name = platform.system().lower()
    candidates = []
    for root in _runtime_search_roots():
        root_path = Path(root)
        if system_name == "darwin":
            candidates.extend(
                [
                    root_path / "vlc" / "lib" / "libvlc.dylib",
                    Path("/Applications/VLC.app/Contents/MacOS/lib/libvlc.dylib"),
                    Path.home() / "Applications" / "VLC.app" / "Contents" / "MacOS" / "lib" / "libvlc.dylib",
                ]
            )
        elif system_name == "linux":
            lib_dir = root_path / "vlc" / "lib"
            candidates.extend(
                [
                    lib_dir / "libvlc.so.5",
                    lib_dir / "libvlc.so",
                    *sorted(lib_dir.glob("libvlc.so*")),
                ]
            )
        else:
            candidates.extend(
                [
                    root_path / "vlc" / "libvlc.dll",
                    root_path / "libvlc.dll",
                ]
            )
    return [str(path) for path in candidates if path and path.is_file()]

# Set after one full scan (PATH additions, PYTHON_VLC_LIB_PATH, DLL dir); later
# calls are no-ops. Only install flows, Settings detection and a silence scan
# that cannot find ffmpeg pass force=True. The lock makes concurrent callers
# wait for a running scan instead of starting their own.
_windows_path_searched = False
_windows_path_lock = threading.Lock()

def _maybe_add_windows_path(force=False):
    """Meticulously find VLC/ffmpeg/yt-dlp and add to PATH for this process."""
    global _windows_path_searched
    if platform.system().lower() != "windows":
        return
    if winreg is None:
        return
    with _windows_path_lock:
        if _windows_path_searched and not force:
            return
        _scan_windows_path()
        _windows_path_searched = True

def _scan_windows_path():
    _log("Starting meticulous Windows path search...")
    candidates = set()
    to_add_front = []
    
    # 0. Check app directory
    app_exe = sys.executable if getattr(sys, 'frozen', False) else __file__
    app_dir = os.path.dirname(os.path.abspath(app_exe))
    candidates.add(app_dir)
    candidates.add(os.path.join(app_dir, "bin"))
    
    # 0.1 General Python Scripts folders (WinGet/Store/Installer locations)
    # Use environment variables to avoid hardcoded user names
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        # Check common Python versions in Programs/Python
        programs_python = os.path.join(local_app_data, "Programs", "Python")
        if os.path.isdir(programs_python):
            try:
                for d in os.listdir(programs_python):
                    scripts = os.path.join(programs_python, d, "Scripts")
                    if os.path.isdir(scripts):
                        to_add_front.append(scripts)
                        candidates.add(scripts)
            except: pass
        candidates.update([
            os.path.join(local_app_data, r"Programs\ffmpeg\bin"),
            os.path.join(local_app_data, r"Programs\FFmpeg\bin"),
            os.path.join(local_app_data, r"Programs\Gyan\FFmpeg\bin"),
            os.path.join(local_app_data, r"Programs\VideoLAN\VLC"),
            os.path.join(local_app_data, r"Programs\VLC"),
            os.path.join(local_app_data, r"Programs\yt-dlp"),
            os.path.join(local_app_data, r"Programs\yt-dlp\bin"),
            os.path.join(local_app_data, r"Microsoft\WindowsApps"),
        ])

    # 1. Common hardcoded paths
    candidates.update([
        r"C:\Program Files\VideoLAN\VLC",
        r"C:\Program Files (x86)\VideoLAN\VLC",
        r"C:\Program Files\ffmpeg\bin",
        r"C:\Program Files (x86)\ffmpeg\bin",
        r"C:\Program Files\Gyan\FFmpeg\bin",
        r"C:\Program Files (x86)\Gyan\FFmpeg\bin",
        r"C:\Program Files\Gyan\FFmpeg",
        r"C:\Program Files (x86)\Gyan\FFmpeg",
        r"C:\ffmpeg\bin",
        r"C:\tools\ffmpeg\bin",
        r"C:\ProgramData\chocolatey\bin",
        r"C:\Program Files\Common Files\VLC",
        r"C:\vlc",
        r"D:\ffmpeg\bin",
        r"D:\vlc",
    ])
    
    # 1.1 Read System and User PATH from Registry directly and EXPAND them
    for hive, subkey in [(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                         (winreg.HKEY_CURRENT_USER, r"Environment")]:
        try:
            with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ) as key:
                p, _ = winreg.QueryValueEx(key, "PATH")
                if p:
                    expanded_p = os.path.expandvars(str(p))
                    for part in expanded_p.split(os.pathsep):
                        part = part.strip('"').strip()
                        if part: candidates.add(part)
        except: pass
    
    # 2. Registry - Specific App Keys
    vlc_registry_paths = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\VideoLAN\VLC"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\VideoLAN\VLC"),
    ]
    
    for hive, subkey in vlc_registry_paths:
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ | view) as key:
                    for val_name in ("InstallDir", "InstallLocation"):
                        try:
                            p, _ = winreg.QueryValueEx(key, val_name)
                            if p: 
                                p_exp = os.path.expandvars(str(p))
                                candidates.add(p_exp)
                                candidates.add(os.path.join(p_exp, "bin"))
                        except: pass
            except: pass

    # 3. Registry - App Paths
    for app in ("vlc.exe", "ffmpeg.exe"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{app}") as key:
                p, _ = winreg.QueryValueEx(key, "")
                if p:
                    p_exp = os.path.expandvars(str(p))
                    candidates.add(os.path.dirname(p_exp))
        except: pass

    # 4. Registry - Uninstall Keys
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for root in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
                     r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"):
            try:
                with winreg.OpenKey(hive, root) as key:
                    for i in range(winreg.QueryInfoKey(key)[0]):
                        try:
                            name = winreg.EnumKey(key, i)
                            with winreg.OpenKey(key, name) as item:
                                try:
                                    disp, _ = winreg.QueryValueEx(item, "DisplayName")
                                    disp_l = str(disp).lower()
                                    if "vlc" in disp_l or "ffmpeg" in disp_l:
                                        loc, _ = winreg.QueryValueEx(item, "InstallLocation")
                                        if loc:
                                            loc_exp = os.path.expandvars(str(loc))
                                            candidates.add(loc_exp)
                                            candidates.add(os.path.join(loc_exp, "bin"))
                                except: pass
                        except: pass
            except: pass

    # 5. User-space (Scoop, WinGet)
    user_p = os.environ.get("USERPROFILE", "")
    if user_p:
        candidates.update([
            os.path.join(user_p, r"scoop\shims"),
            os.path.join(user_p, r"scoop\apps\ffmpeg\current\bin"),
            os.path.join(user_p, r"scoop\apps\vlc\current"),
            os.path.join(user_p, r"AppData\Local\Microsoft\WinGet\Packages"),
            os.path.join(user_p, r"AppData\Local\Microsoft\WinGet\Links"),
        ])

    # 6. Scan WinGet Packages root specifically
    if local_app_data:
        winget_root = os.path.join(local_app_data, "Microsoft", "WinGet", "Packages")
        if os.path.isdir(winget_root):
            try:
                for d in os.listdir(winget_root):
                    if "vlc" in d.lower() or "ffmpeg" in d.lower() or "yt-dlp" in d.lower():
                        base = os.path.join(winget_root, d)
                        candidates.add(base)
                        for root, dirs, files in os.walk(base):
                            if (
                                "ffmpeg.exe" in files
                                or "vlc.exe" in files
                                or "libvlc.dll" in files
                                or "yt-dlp.exe" in files
                            ):
                                candidates.add(root)
                                break
            except: pass

    # 7. Add to process PATH
    current_path = os.environ.get("PATH", "")
    current_paths_lower = [p.lower().strip('"').strip() for p in current_path.split(os.pathsep) if p.strip()]
    
    to_add = []
    # Add front-prioritized candidates first
    for p in to_add_front:
        if p and os.path.isdir(p):
            p_abs = os.path.abspath(p)
            if p_abs.lower() not in current_paths_lower:
                to_add.append(p_abs)
                current_paths_lower.append(p_abs.lower())

    for p in candidates:
        if p and os.path.isdir(p):
            p_abs = os.path.abspath(p)
            if p_abs.lower() not in current_paths_lower:
                to_add.append(p_abs)
                current_paths_lower.append(p_abs.lower())
    
    if to_add:
        _log(f"Adding to PATH: {';'.join(to_add)}")
        os.environ["PATH"] = os.pathsep.join(to_add + [current_path])
    
    # 8. Explicitly set VLC lib path if found
    for p in candidates:
        if p and os.path.isdir(p):
            dll = os.path.join(p, "libvlc.dll")
            if os.path.isfile(dll):
                _log(f"Found libvlc.dll at {dll}")
                os.environ["PYTHON_VLC_LIB_PATH"] = dll
                if hasattr(os, "add_dll_directory"):
                    try:
                        os.add_dll_directory(p)
                    except: pass
                break

# User-configured explicit executable paths take the highest detection priority.
# Populated from config (custom_ffmpeg_path / custom_ffprobe_path / custom_ytdlp_path)
# via set_user_tool_paths() at startup and whenever settings change.
_USER_TOOL_PATHS = {}


def _canon_tool_name(name):
    return str(name or "").strip().lower().replace(".exe", "")


def set_user_tool_paths(mapping):
    """Register user-chosen executable paths so detection prefers them.

    `mapping` keys are tool names ("ffmpeg", "ffprobe", "yt-dlp", "vlc") and
    values are an explicit file path (or a directory containing the tool).
    Empty values are ignored. Replaces any previously registered overrides.
    """
    global _USER_TOOL_PATHS
    cleaned = {}
    try:
        items = list((mapping or {}).items())
    except Exception:
        items = []
    for key, value in items:
        tool = _canon_tool_name(key)
        path = str(value or "").strip().strip('"')
        if tool and path:
            cleaned[tool] = path
    _USER_TOOL_PATHS = cleaned


def _user_tool_path(exe_base, exe_candidates):
    """Resolve a user-configured override for exe_base to a concrete file, if any."""
    raw = _USER_TOOL_PATHS.get(_canon_tool_name(exe_base))
    if not raw:
        return None
    try:
        candidate = os.path.expandvars(os.path.expanduser(raw))
    except Exception:
        candidate = raw
    try:
        if os.path.isfile(candidate):
            return candidate
        if os.path.isdir(candidate):
            for exe_file in exe_candidates:
                full = os.path.join(candidate, exe_file)
                if os.path.isfile(full):
                    return full
    except Exception:
        return None
    return None


def _expand_path_globs(patterns):
    """Expand dir patterns (env vars, ~, and glob wildcards) to existing dirs."""
    out = set()
    for pat in patterns or ():
        if not pat:
            continue
        try:
            expanded = os.path.expandvars(os.path.expanduser(str(pat)))
        except Exception:
            continue
        if any(ch in expanded for ch in "*?["):
            try:
                for match in glob.glob(expanded):
                    if os.path.isdir(match):
                        out.add(match)
            except Exception:
                continue
        else:
            out.add(expanded)
    return out


def _version_arg_for_tool(tool):
    # ffmpeg/ffprobe use a single-dash -version; yt-dlp uses --version.
    return "-version" if _canon_tool_name(tool) in ("ffmpeg", "ffprobe") else "--version"


def _validate_executable(path, tool=None, timeout=6):
    """Run the tool's harmless version command; return True on exit code 0."""
    if not path or not os.path.isfile(path):
        return False
    version_arg = _version_arg_for_tool(tool if tool else os.path.basename(path))
    creationflags = 0x08000000 if platform.system().lower() == "windows" else 0
    try:
        res = subprocess.run(
            [path, version_arg],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=creationflags,
            startupinfo=_get_startup_info(),
            timeout=timeout,
            check=False,
        )
        return res.returncode == 0
    except Exception:
        return False


def _collect_tool_candidates(tool_name):
    tool = str(tool_name).lower().replace(".exe", "")
    dirs = set()
    search_roots = set()
    runtime_roots = _runtime_search_roots()
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    program_files = os.environ.get("ProgramFiles", "")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", "")
    program_w6432 = os.environ.get("ProgramW6432", "")
    user_p = os.environ.get("USERPROFILE", "")
    choco_root = os.environ.get("ChocolateyInstall", r"C:\ProgramData\chocolatey")

    if user_p:
        dirs.update([
            os.path.join(user_p, r"scoop\shims"),
            os.path.join(user_p, r"scoop\apps\ffmpeg\current\bin"),
            os.path.join(user_p, r"scoop\apps\vlc\current"),
        ])

    for root in runtime_roots:
        dirs.add(root)
        dirs.add(os.path.join(root, "bin"))
        if tool == "vlc":
            dirs.add(os.path.join(root, "vlc"))
            dirs.add(os.path.join(root, "vlc", "bin"))
            search_roots.add(os.path.join(root, "vlc"))

    if tool == "vlc":
        for base in (program_w6432, program_files, program_files_x86):
            if base:
                dirs.add(os.path.join(base, "VideoLAN", "VLC"))
        if local_app_data:
            dirs.add(os.path.join(local_app_data, "Programs", "VideoLAN", "VLC"))
            dirs.add(os.path.join(local_app_data, "Programs", "VLC"))
        dirs.update([
            r"C:\Program Files\VideoLAN\VLC",
            r"C:\Program Files (x86)\VideoLAN\VLC",
            r"C:\Program Files\Common Files\VLC",
            r"C:\vlc",
            r"D:\vlc",
        ])
        if choco_root:
            dirs.add(os.path.join(choco_root, "lib", "vlc", "tools"))
            dirs.add(os.path.join(choco_root, "bin"))
        if platform.system().lower() == "darwin":
            dirs.add("/Applications/VLC.app/Contents/MacOS")
            dirs.add(os.path.join(os.path.expanduser("~/Applications"), "VLC.app", "Contents", "MacOS"))

    # ffprobe ships alongside ffmpeg in every common Windows build, so it shares
    # the same candidate directories (Gyan/Scoop/Choco/WinGet all co-locate them).
    if tool in ("ffmpeg", "ffprobe"):
        for base in (program_w6432, program_files, program_files_x86):
            if base:
                dirs.add(os.path.join(base, "Gyan", "FFmpeg", "bin"))
                dirs.add(os.path.join(base, "FFmpeg", "bin"))
                dirs.add(os.path.join(base, "ffmpeg", "bin"))
        if local_app_data:
            dirs.add(os.path.join(local_app_data, "Programs", "ffmpeg", "bin"))
            dirs.add(os.path.join(local_app_data, "Programs", "FFmpeg", "bin"))
            dirs.add(os.path.join(local_app_data, "Programs", "Gyan", "FFmpeg", "bin"))
            search_roots.add(os.path.join(local_app_data, "BlindRSS", "ffmpeg", "extract"))
        dirs.update([
            r"C:\Program Files\Gyan\FFmpeg\bin",
            r"C:\Program Files (x86)\Gyan\FFmpeg\bin",
            r"C:\Program Files\ffmpeg\bin",
            r"C:\Program Files (x86)\ffmpeg\bin",
            r"C:\ffmpeg\bin",
            r"C:\tools\ffmpeg\bin",
            r"D:\ffmpeg\bin",
        ])
        if choco_root:
            dirs.add(os.path.join(choco_root, "bin"))
            dirs.add(os.path.join(choco_root, "lib", "ffmpeg", "tools", "ffmpeg", "bin"))

    if tool == "yt-dlp":
        base_dir = os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False) else os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        dirs.add(os.path.join(base_dir, "bin"))
        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            dirs.add(os.path.join(sys._MEIPASS, "bin"))
        if local_app_data:
            dirs.add(os.path.join(local_app_data, "Programs", "yt-dlp"))
            dirs.add(os.path.join(local_app_data, "Programs", "yt-dlp", "bin"))
            dirs.add(os.path.join(local_app_data, "Microsoft", "WinGet", "Links"))
            dirs.add(os.path.join(local_app_data, "Microsoft", "WindowsApps"))
        if choco_root:
            dirs.add(os.path.join(choco_root, "bin"))

    # --- Comprehensive portable / package-manager / cross-platform locations ---
    # These complement the directories above. Versioned/generated folder names
    # (Scoop "current", Chocolatey "tools\<ver>", WinGet "<id>_<hash>\<ver>",
    # pip "Python3xx") are resolved with glob so we never blind-scan the drive.
    appdata = os.environ.get("APPDATA", "")
    program_data = os.environ.get("ProgramData", os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    glob_patterns = []

    if tool in ("ffmpeg", "ffprobe"):
        for root in runtime_roots:
            dirs.add(os.path.join(root, "tools", "ffmpeg", "bin"))
        if user_p:
            dirs.add(os.path.join(user_p, "bin"))
            dirs.add(os.path.join(user_p, "ffmpeg", "bin"))
            glob_patterns.extend([
                os.path.join(user_p, r"scoop\shims"),
                os.path.join(user_p, r"scoop\apps\ffmpeg\current\bin"),
                os.path.join(user_p, r"scoop\apps\ffmpeg-essentials\current\bin"),
                os.path.join(user_p, r"scoop\apps\ffmpeg-shared\current\bin"),
                os.path.join(user_p, r"scoop\apps\ffmpeg-gyan-nightly\current\bin"),
            ])
        if program_data:
            glob_patterns.extend([
                os.path.join(program_data, r"scoop\shims"),
                os.path.join(program_data, r"scoop\apps\ffmpeg\current\bin"),
            ])
        if choco_root:
            glob_patterns.extend([
                os.path.join(choco_root, "bin"),
                os.path.join(choco_root, r"lib\ffmpeg\tools\*\bin"),
                os.path.join(choco_root, r"lib\ffmpeg-full\tools\*\bin"),
                os.path.join(choco_root, r"lib\ffmpeg-shared\tools\*\bin"),
            ])
        if local_app_data:
            dirs.add(os.path.join(local_app_data, r"Microsoft\WinGet\Links"))
            glob_patterns.extend([
                os.path.join(local_app_data, r"Microsoft\WinGet\Packages\Gyan.FFmpeg_*\*\bin"),
                os.path.join(local_app_data, r"Microsoft\WinGet\Packages\yt-dlp.FFmpeg_*\*\bin"),
            ])
        dirs.update([
            r"C:\msys64\ucrt64\bin",
            r"C:\msys64\mingw64\bin",
            r"C:\cygwin64\bin",
        ])

    if tool == "yt-dlp":
        for root in runtime_roots:
            dirs.add(os.path.join(root, "tools", "yt-dlp"))
            for venv in ("venv", ".venv", "env"):
                dirs.add(os.path.join(root, venv, "Scripts"))
        if user_p:
            dirs.add(os.path.join(user_p, "bin"))
            glob_patterns.extend([
                os.path.join(user_p, r"scoop\shims"),
                os.path.join(user_p, r"scoop\apps\yt-dlp\current"),
                os.path.join(user_p, r".local\bin"),
            ])
        if program_data:
            glob_patterns.extend([
                os.path.join(program_data, r"scoop\shims"),
                os.path.join(program_data, r"scoop\apps\yt-dlp\current"),
            ])
        if choco_root:
            glob_patterns.extend([
                os.path.join(choco_root, "bin"),
                os.path.join(choco_root, r"lib\yt-dlp\tools"),
            ])
        if local_app_data:
            glob_patterns.extend([
                os.path.join(local_app_data, r"Microsoft\WinGet\Packages\yt-dlp.yt-dlp_*"),
                os.path.join(local_app_data, r"Programs\Python\Python*\Scripts"),
            ])
        if appdata:
            glob_patterns.append(os.path.join(appdata, r"Python\Python*\Scripts"))
        dirs.update([
            r"C:\msys64\usr\bin",
            r"C:\cygwin64\bin",
        ])

    # POSIX locations matter when BlindRSS is run from source on macOS/Linux.
    if platform.system().lower() != "windows":
        dirs.update([
            "/usr/bin",
            "/usr/local/bin",
            "/snap/bin",
            "/opt/homebrew/bin",
            "/opt/local/bin",
            os.path.expanduser("~/.local/bin"),
        ])

    dirs.update(_expand_path_globs(glob_patterns))

    if local_app_data:
        winget_root = os.path.join(local_app_data, "Microsoft", "WinGet", "Packages")
        if os.path.isdir(winget_root):
            search_roots.add(winget_root)

    return dirs, search_roots

def _find_executable_path(exe_name, extra_dirs=None):
    exe_base = str(exe_name).strip()
    if not exe_base:
        return None
    system_name = platform.system().lower()
    exe_candidates = []
    if exe_base:
        exe_candidates.append(exe_base)
    if system_name == "windows":
        if not exe_base.lower().endswith(".exe"):
            exe_candidates.append(f"{exe_base}.exe")
    elif exe_base.lower().endswith(".exe"):
        exe_candidates.append(exe_base[:-4])
    exe_candidates = [candidate for i, candidate in enumerate(exe_candidates) if candidate and candidate not in exe_candidates[:i]]

    # 1. A path the user explicitly chose in Settings wins over everything.
    user_override = _user_tool_path(exe_base, exe_candidates)
    if user_override:
        return user_override

    # 1.1 The yt-dlp copy _ensure_yt_dlp_cli verified and keeps on the nightly
    #     channel beats PATH, where _maybe_add_windows_path puts WinGet/pip
    #     installs (often stale) first.
    if _canon_tool_name(exe_base) == "yt-dlp" and _managed_ytdlp_exe and os.path.isfile(_managed_ytdlp_exe):
        return _managed_ytdlp_exe

    try:
        _maybe_add_windows_path()
    except Exception:
        pass

    # 2. PATH (shutil.which) is consulted before any hard-coded package paths so a
    #    properly-installed/up-to-date copy is preferred over an old portable one.
    for candidate in exe_candidates:
        exe = shutil.which(candidate)
        if exe and os.path.isfile(exe):
            return exe

    # 3. Frozen app bundles carry their own media tools. Prefer those ordered
    # runtime roots over the unordered generic candidate set when PATH lookup
    # is unavailable or has been stripped by the launcher.
    if getattr(sys, "frozen", False):
        for root in _runtime_search_roots():
            for d in (root, os.path.join(root, "bin")):
                for exe_file in exe_candidates:
                    exe_path = os.path.join(d, exe_file)
                    if os.path.isfile(exe_path):
                        return exe_path

    if system_name == "windows":
        try:
            res = subprocess.run(
                ["where", exe_base],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.DEVNULL,
                text=True,
                creationflags=0x08000000,
                startupinfo=_get_startup_info(),
                timeout=5
            )
            if res.returncode == 0 and res.stdout:
                first_found = res.stdout.splitlines()[0].strip()
                if os.path.isfile(first_found):
                    return first_found
        except Exception:
            pass

    candidates, search_roots = _collect_tool_candidates(exe_base)
    if extra_dirs:
        for d in extra_dirs:
            if d:
                candidates.add(d)

    for d in candidates:
        if not d:
            continue
        try:
            d_abs = os.path.abspath(d)
        except Exception:
            d_abs = d
        for exe_file in exe_candidates:
            exe_path = os.path.join(d_abs, exe_file)
            if os.path.isfile(exe_path):
                return exe_path

    for root in search_roots:
        if not root or not os.path.isdir(root):
            continue
        try:
            for cur_root, _, files in os.walk(root):
                for exe_file in exe_candidates:
                    if exe_file in files:
                        return os.path.join(cur_root, exe_file)
        except Exception:
            continue

    return None

def _set_vlc_lib_path(vlc_dir):
    if not vlc_dir:
        return
    dll = os.path.join(vlc_dir, "libvlc.dll")
    if os.path.isfile(dll):
        os.environ["PYTHON_VLC_LIB_PATH"] = dll
        if hasattr(os, "add_dll_directory"):
            try:
                os.add_dll_directory(vlc_dir)
            except Exception:
                pass

def _ensure_tool_on_path(tool_name):
    exe_path = _find_executable_path(tool_name)
    if not exe_path:
        return False
    bin_dir = os.path.dirname(exe_path)
    _add_bin_to_process_path(bin_dir)
    _add_bin_to_user_path(bin_dir)
    if str(tool_name).lower().startswith("vlc"):
        _set_vlc_lib_path(bin_dir)
    return True

def _update_marker_path(marker_name):
    temp_dir = os.environ.get("TEMP", os.environ.get("TMP", tempfile.gettempdir()))
    return os.path.join(temp_dir, f"blindrss_last_{marker_name}.txt")


def _mark_update_checked(marker_name):
    """Start the 24h throttle window for a check that actually succeeded."""
    try:
        with open(_update_marker_path(marker_name), "w") as f:
            f.write(str(time.time()))
    except Exception:
        pass


def _should_check_updates(marker_name, mark=True):
    """Throttles specific checks to once every 24 hours.

    ``mark=False`` only reads the throttle; the caller then calls
    :func:`_mark_update_checked` once the update has actually succeeded. That
    matters for yt-dlp: marking up front meant a *failed* update still burned
    the 24h window, so a copy that could not update stayed stale indefinitely
    and YouTube extraction broke a few weeks later.
    """
    marker = _update_marker_path(marker_name)
    try:
        if os.path.isfile(marker):
            mtime = os.path.getmtime(marker)
            if (time.time() - mtime) < 86400:
                _log(f"Throttle active for {marker_name} (last check: {time.ctime(mtime)})")
                return False
        if mark:
            _mark_update_checked(marker_name)
    except: pass
    return True

def has(cmd, version_arg="-version"):
    """Robust verification of executable availability."""
    # 1. Check PATH via shutil.which
    exe = shutil.which(cmd) or shutil.which(f"{cmd}.exe")
    if exe:
        if os.path.isfile(exe):
            _log(f"Found {cmd} at {exe} via which.")
            return True

    if platform.system().lower() == "windows":
        try:
            # 2. Use 'where' command as a fallback
            res = subprocess.run(
                ["where", cmd],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.DEVNULL,
                text=True,
                creationflags=0x08000000,
                startupinfo=_get_startup_info(),
                timeout=5
            )
            if res.returncode == 0 and res.stdout:
                first_found = res.stdout.splitlines()[0].strip()
                if os.path.isfile(first_found):
                    _log(f"'where' found {cmd} at {first_found}")
                    return True
        except: pass
    return False

def _has_winget():
    if platform.system().lower() != "windows":
        return False
    exe = shutil.which("winget") or shutil.which("winget.exe")
    if exe:
        return True
    try:
        res = subprocess.run(
            ["winget", "--version"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=0x08000000,
            startupinfo=_get_startup_info(),
            timeout=5
        )
        return res.returncode == 0
    except Exception:
        return False

def _winget_install(package_id, scope=None):
    if platform.system().lower() != "windows":
        return False
    if not _has_winget():
        _log("Winget not available.")
        return False
    cmd = ["winget", "install", "-e", "--id", package_id]
    cmd += ["--accept-package-agreements", "--accept-source-agreements", "--no-upgrade", "--disable-interactivity"]
    if scope:
        cmd += ["--scope", scope]
    rc = _run_quiet(cmd)
    if rc == 0:
        return True
    _log(f"Winget install failed for {package_id} with rc={rc}")
    return False

def _brew_path():
    """Locate the Homebrew executable on macOS.

    `shutil.which` misses brew when the app is launched from Finder/LaunchAgent
    with a minimal PATH, so also probe the two standard prefixes: Apple Silicon
    (/opt/homebrew) and Intel (/usr/local).
    """
    if platform.system().lower() != "darwin":
        return None
    exe = shutil.which("brew")
    if exe:
        return exe
    for candidate in ("/opt/homebrew/bin/brew", "/usr/local/bin/brew"):
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def _has_brew():
    return bool(_brew_path())


def _brew_install(name, cask=False):
    """Install a Homebrew formula (or cask). Returns True on success."""
    if platform.system().lower() != "darwin":
        return False
    brew = _brew_path()
    if not brew:
        _log("Homebrew not available.")
        return False
    cmd = [brew, "install"]
    if cask:
        cmd.append("--cask")
    cmd.append(name)
    # Non-interactive so a Finder-launched app never blocks on a prompt.
    env_note = "--cask " if cask else ""
    _log(f"Installing {env_note}{name} via Homebrew...")
    rc = _run_quiet(cmd)
    if rc == 0:
        return True
    _log(f"Homebrew install failed for {name} with rc={rc}")
    return False


def _download_file(url, dest_path):
    try:
        from core import utils
        resp = utils.safe_requests_get(url, stream=True, timeout=30)
        resp.raise_for_status()
        with open(dest_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1024 * 512):
                if chunk:
                    f.write(chunk)
        return True
    except Exception as e:
        _log(f"Download failed ({url}): {e}")
        return False

def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _verify_download_checksum(path, expected_sha256, tool_name):
    """True only when ``path`` hashes to the pinned value.

    A mismatch deletes the download and logs one plain sentence (the GUI
    points the user at this log when an install ends incomplete); nothing
    unverified is ever extracted or run.
    """
    try:
        actual = _sha256_file(path)
    except Exception as e:
        _log(f"Could not check the downloaded {tool_name} file: {e}")
        actual = ""
    if actual.lower() == expected_sha256.lower():
        return True
    try:
        os.remove(path)
    except Exception:
        pass
    _log(
        f"The downloaded {tool_name} file did not match the checksum "
        f"BlindRSS expects, so it was deleted and nothing was installed "
        f"from it. Check your connection and try installing again."
    )
    return False


# Direct-download fallbacks, used only when WinGet is unavailable or its
# install did not land. WinGet stays first on purpose: it is the managed
# copy (updates, uninstall) and WinGet itself verifies the manifest
# SHA-256. These pins cover the unmanaged path, so both are exact files
# with the publisher's SHA-256, verified fail-closed before anything is
# extracted or run.
#
# FFmpeg: BtbN (FFmpeg-Builds) GPL shared build, pinned 2026-12-11 after
# gyan.dev returned 503 to GitHub runners seven times that day; the old
# fallback was the unpinned, unchecked gyan.dev essentials zip. GPL, not
# LGPL: the vendored Caster engine encodes libx264 and the MP3 presets
# need libmp3lame. Shared, not static: ffmpeg + ffprobe (yt-dlp needs
# both, in the same directory) plus their DLLs are a 92 MB download
# against 205 MB for the static pair, and this exact shared build is the
# one BlindRSS-Rust CI bundles and smokes with real libx264 + AAC HLS,
# libmp3lame MP3 and ffprobe runs, while Caster CI smoke-verified the
# same build's gdigrab/ddagrab/dshow capture and h264 qsv/amf/nvenc/mf
# probe chain. The tag is a MONTH-END autobuild on purpose: upstream
# prunes daily autobuilds after about two weeks and keeps month-ends.
# To bump: pick a newer month-end tag, take the win64-gpl-shared asset
# and its line from that release's checksums.sha256, update both values.
_FFMPEG_FALLBACK_URL = (
    "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/"
    "autobuild-2026-11-30-12-45/"
    "ffmpeg-n9.1-7-gb19b76de55-win64-gpl-shared-9.1.zip"
)
_FFMPEG_FALLBACK_SHA256 = (
    "65b78c3dd8e2885e1ac98f8ff39ae04fde4d88e9373fe30f24b87a4644ff3df4"
)
# VLC was already version-pinned; the hash is VideoLAN's published
# vlc-3.0.21-win64.exe.sha256 beside the installer.
_VLC_FALLBACK_URL = "https://get.videolan.org/vlc/3.0.21/win64/vlc-3.0.21-win64.exe"
_VLC_FALLBACK_SHA256 = (
    "9742689a50e96ddc04d80ceff046b28da2beefd617be18166f8c5e715ec60c59"
)


def _install_vlc_fallback():
    if platform.system().lower() != "windows":
        return False
    temp_dir = tempfile.gettempdir()
    exe_path = os.path.join(temp_dir, f"BlindRSS_VLC_Install_{os.getpid()}.exe")
    _log(f"Downloading VLC from {_VLC_FALLBACK_URL}...")
    if not _download_file(_VLC_FALLBACK_URL, exe_path):
        return False
    if not _verify_download_checksum(exe_path, _VLC_FALLBACK_SHA256, "VLC"):
        return False

    # Run silently
    # /S = Silent, /L=1033 = English
    _log("Running VLC installer silently...")
    rc = _run_quiet([exe_path, "/L=1033", "/S"])
    if rc == 0:
        return True
    _log(f"VLC install failed with rc={rc}")
    return False


def _extract_ffmpeg_zip(zip_path, dest_dir):
    """Extract the pinned FFmpeg zip's ``bin/`` and licence into dest_dir.

    Only ``<top>/bin/<file>`` and ``<top>/LICENSE.txt`` land on disk
    (nothing here uses the docs, headers or import libraries), keeping
    ffmpeg, ffprobe, ffplay and their DLLs together in one directory
    with the GPL licence kept in the directory above it. Every
    member name is validated first and one bad name refuses the whole
    archive: no absolute paths, drive letters, ``..`` steps or symlinks,
    even though the checksum already pinned the bytes. Returns the
    extracted ``bin`` directory, or "" when the archive is not the layout
    the pin promises (ffmpeg and ffprobe together).
    """
    with zipfile.ZipFile(zip_path, "r") as zf:
        wanted = []
        for info in zf.infolist():
            name = str(info.filename or "").replace("\\", "/")
            if name.endswith("/"):
                continue
            parts = name.split("/")
            if (
                name.startswith("/")
                or ":" in parts[0]
                or any(part in ("", ".", "..") for part in parts)
                # Unix symlink, when the archive carries Unix modes.
                or (info.external_attr >> 16) & 0o170000 == 0o120000
            ):
                _log(f"Refusing the FFmpeg archive: unsafe entry {name!r}.")
                return ""
            if len(parts) == 3 and parts[1] == "bin":
                wanted.append((info, parts))
            elif len(parts) == 2 and parts[1] == "LICENSE.txt":
                wanted.append((info, parts))
        bin_names = {parts[2].lower() for _i, parts in wanted if len(parts) == 3}
        if not {"ffmpeg.exe", "ffprobe.exe"} <= bin_names:
            _log("The FFmpeg archive does not contain ffmpeg and ffprobe together.")
            return ""
        ffmpeg_dir = ""
        for info, parts in wanted:
            target = os.path.join(dest_dir, *parts)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
            if len(parts) == 3 and parts[2].lower() == "ffmpeg.exe":
                ffmpeg_dir = os.path.dirname(target)
        return ffmpeg_dir


def _install_ffmpeg_fallback():
    if platform.system().lower() != "windows":
        return False
    local_app_data = os.environ.get("LOCALAPPDATA", tempfile.gettempdir())
    base_dir = os.path.join(local_app_data, "BlindRSS", "ffmpeg")
    os.makedirs(base_dir, exist_ok=True)
    zip_path = os.path.join(base_dir, "ffmpeg.zip")
    _log(f"Downloading FFmpeg from {_FFMPEG_FALLBACK_URL}...")
    if not _download_file(_FFMPEG_FALLBACK_URL, zip_path):
        return False
    if not _verify_download_checksum(zip_path, _FFMPEG_FALLBACK_SHA256, "FFmpeg"):
        return False
    # Extract beside any existing install and swap only once the new copy
    # is complete, so a failed download or extraction never destroys a
    # working ffmpeg (this runs when detection already came up empty, but
    # a half-deleted extract dir is how installs stay broken).
    extract_dir = os.path.join(base_dir, "extract")
    staging_dir = extract_dir + ".new"
    try:
        shutil.rmtree(staging_dir, ignore_errors=True)
        os.makedirs(staging_dir, exist_ok=True)
        staged_bin = _extract_ffmpeg_zip(zip_path, staging_dir)
        if not staged_bin:
            shutil.rmtree(staging_dir, ignore_errors=True)
            return False
        shutil.rmtree(extract_dir, ignore_errors=True)
        os.replace(staging_dir, extract_dir)
        ffmpeg_dir = os.path.join(
            extract_dir, os.path.relpath(staged_bin, staging_dir)
        )
    except Exception as e:
        _log(f"Failed to extract ffmpeg zip: {e}")
        shutil.rmtree(staging_dir, ignore_errors=True)
        return False
    try:
        os.remove(zip_path)
    except Exception:
        pass
    _add_bin_to_user_path(ffmpeg_dir)
    current = os.environ.get("PATH", "")
    if ffmpeg_dir not in current.split(os.pathsep):
        os.environ["PATH"] = os.pathsep.join([ffmpeg_dir, current])
    _log(f"Installed ffmpeg fallback to {ffmpeg_dir}")
    return True

def _is_ytdlp_available():
    return _find_executable_path("yt-dlp") is not None

def _winget_has_package(package_id):
    """Check if winget thinks the package is already installed."""
    if platform.system().lower() != "windows":
        return False
    if not _has_winget():
        return False
    try:
        # Use 'winget list --id <id>' to check for existence
        res = subprocess.run(
            ["winget", "list", "--id", package_id, "--source", "winget"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            creationflags=0x08000000,
            startupinfo=_get_startup_info(),
            timeout=15
        )
        if res.returncode == 0 and package_id.lower() in res.stdout.decode('utf-8', 'ignore').lower():
            _log(f"Winget reports package {package_id} is already installed.")
            return True
    except: 
        pass
    return False

def check_media_tools_status():
    """Returns tuple (vlc_missing, ffmpeg_missing, ytdlp_missing)."""
    _maybe_add_windows_path()

    vlc_exe = _find_executable_path("vlc")
    if vlc_exe:
        vlc_present = True
        _add_bin_to_process_path(os.path.dirname(vlc_exe))
        _set_vlc_lib_path(os.path.dirname(vlc_exe))
    else:
        vlc_present = False
        if os.environ.get("PYTHON_VLC_LIB_PATH") and os.path.isfile(os.environ["PYTHON_VLC_LIB_PATH"]):
            vlc_present = True
        if not vlc_present:
            vlc_lib_candidates = _candidate_vlc_lib_paths()
            if vlc_lib_candidates:
                vlc_present = True
                os.environ.setdefault("PYTHON_VLC_LIB_PATH", vlc_lib_candidates[0])
        if not vlc_present and _winget_has_package("VideoLAN.VLC"):
            vlc_present = True

    ffmpeg_exe = _find_executable_path("ffmpeg")
    if ffmpeg_exe:
        ff_present = True
        ff_dir = os.path.dirname(ffmpeg_exe)
        _add_bin_to_process_path(ff_dir)
        # ffprobe ships beside ffmpeg; ensure its directory is searched first so
        # yt-dlp (which shells out to ffprobe) finds a matching build.
        ffprobe_exe = _find_executable_path("ffprobe", extra_dirs=[ff_dir])
        if ffprobe_exe:
            _add_bin_to_process_path(os.path.dirname(ffprobe_exe))
    else:
        ff_present = False
        if _winget_has_package("Gyan.FFmpeg"):
            ff_present = True

    ytdlp_exe = _find_executable_path("yt-dlp")
    if ytdlp_exe:
        ytdlp_present = True
        _add_bin_to_process_path(os.path.dirname(ytdlp_exe))
    else:
        ytdlp_present = False
        if _winget_has_package("yt-dlp.yt-dlp"):
            ytdlp_present = True

    return (not vlc_present, not ff_present, not ytdlp_present)


def detect_media_tool_paths(validate=True, tools=("ffmpeg", "ffprobe", "yt-dlp")):
    """Resolve current detected paths for media tools, for the Settings display.

    Returns {tool: {"path": str|None, "valid": bool|None}}. Honors user overrides
    and the full ordered search. When `validate` is True each found executable is
    run with its harmless version command (`ffmpeg -version`, `yt-dlp --version`).
    Uses only the bounded candidate search — it never blind-scans the drive.
    """
    try:
        _maybe_add_windows_path(force=True)
    except Exception:
        pass
    result = {}
    ffmpeg_dir = None
    for tool in tools:
        canon = _canon_tool_name(tool)
        extra = [ffmpeg_dir] if (canon == "ffprobe" and ffmpeg_dir) else None
        try:
            path = _find_executable_path(tool, extra_dirs=extra)
        except Exception:
            path = None
        if canon == "ffmpeg" and path:
            # ntpath handles a configured Windows path even when this helper is
            # exercised from a non-Windows host (for example, cross-platform tests).
            ffmpeg_dir = os.path.dirname(path) or ntpath.dirname(path)
        valid = None
        if path and validate:
            valid = _validate_executable(path, tool=tool)
        result[canon] = {"path": path, "valid": valid}
    return result

def _wait_for_executable(tool_name, timeout=30):
    """Polls for the executable to appear on the system."""
    try:
        _maybe_add_windows_path(force=True)  # pick up PATH entries an install just added
    except Exception:
        pass
    start = time.time()
    while (time.time() - start) < timeout:
        if _find_executable_path(tool_name):
            return True
        time.sleep(1)
    return False

def _install_media_tools_macos(vlc=True, ffmpeg=True, ytdlp=False):
    """Install missing media tools on macOS via Homebrew.

    VLC is a cask (app bundle); ffmpeg and yt-dlp are formulae. Each install is
    verified by polling for the executable so a reported success that didn't
    actually land is logged rather than silently trusted.
    """
    if not _has_brew():
        _log("Homebrew not available; cannot auto-install media tools on macOS.")
        return

    if vlc:
        if not _brew_install("vlc", cask=True):
            _log("Homebrew VLC install failed.")
        if not _wait_for_executable("vlc"):
            _log("VLC installation verification failed.")

    if ffmpeg:
        if not _brew_install("ffmpeg"):
            _log("Homebrew FFmpeg install failed.")
        if not _wait_for_executable("ffmpeg"):
            _log("FFmpeg installation verification failed.")

    if ytdlp:
        if not _brew_install("yt-dlp"):
            _log("Homebrew yt-dlp install failed.")
        if not _wait_for_executable("yt-dlp"):
            _log("yt-dlp installation verification failed.")

    if vlc:
        _ensure_tool_on_path("vlc")
    if ffmpeg:
        _ensure_tool_on_path("ffmpeg")
    if ytdlp:
        _ensure_tool_on_path("yt-dlp")


def install_media_tools(vlc=True, ffmpeg=True, ytdlp=False):
    """Installs missing media tools.

    Windows uses winget (with direct-download fallbacks); macOS uses Homebrew.
    Other platforms have no automated path.
    """
    system = platform.system().lower()
    if system == "darwin":
        _install_media_tools_macos(vlc=vlc, ffmpeg=ffmpeg, ytdlp=ytdlp)
        return
    if system != "windows":
        return

    def _winget_install_with_fallback(package_id):
        if _winget_install(package_id, scope="user"):
            return True
        return _winget_install(package_id)

    winget_ok = _has_winget()

    if vlc:
        if winget_ok:
            _log("Installing VLC via winget...")
            if not _winget_install_with_fallback("VideoLAN.VLC"):
                _log("Winget VLC install failed; trying direct download.")
                _install_vlc_fallback()
            elif not _wait_for_executable("vlc"):
                 _log("Winget reported success but VLC not found; trying direct download.")
                 _install_vlc_fallback()
        else:
            _log("Winget unavailable; trying direct download for VLC.")
            _install_vlc_fallback()
        
        # Final check for VLC
        if not _wait_for_executable("vlc"):
            _log("VLC installation verification failed.")

    if ffmpeg:
        if winget_ok:
            _log("Installing FFmpeg via winget...")
            if not _winget_install_with_fallback("Gyan.FFmpeg"):
                _log("Winget FFmpeg install failed; trying fallback download.")
                _install_ffmpeg_fallback()
            elif not _wait_for_executable("ffmpeg"):
                 _log("Winget reported success but FFmpeg not found; trying fallback download.")
                 _install_ffmpeg_fallback()
        else:
            _log("Winget unavailable; trying FFmpeg fallback download.")
            _install_ffmpeg_fallback()
            
        # Final check for FFmpeg
        if not _wait_for_executable("ffmpeg"):
             _log("FFmpeg installation verification failed.")

    if ytdlp:
        if winget_ok:
            _log("Installing yt-dlp via winget...")
            if not _winget_install_with_fallback("yt-dlp.yt-dlp"):
                 _log("Winget yt-dlp install failed; ensuring standalone binary.")
                 _ensure_yt_dlp_cli()
            elif not _wait_for_executable("yt-dlp"):
                 _log("Winget reported success but yt-dlp not found; ensuring standalone binary.")
                 _ensure_yt_dlp_cli()
            else:
                 _ensure_yt_dlp_cli() 
        else:
            _log("Winget unavailable; ensuring standalone yt-dlp binary.")
            _ensure_yt_dlp_cli()
            
        # Final check for yt-dlp
        if not _wait_for_executable("yt-dlp"):
             _log("yt-dlp installation verification failed.")

    _maybe_add_windows_path(force=True)

    if vlc:
        _ensure_tool_on_path("vlc")
    if ffmpeg:
        _ensure_tool_on_path("ffmpeg")
    if ytdlp:
        _ensure_tool_on_path("yt-dlp")

def ensure_media_tools():
    """Robust detection of media tools (Path setup only)."""
    _maybe_add_windows_path()
    # Automatic installation has been moved to interactive prompt in GUI.
    return

def _ytdlp_runtime_bin_dir():
    """Directory for the runtime-managed (downloaded/self-updated) yt-dlp.exe.

    Installed (Program Files) builds must never write to the read-only install
    directory, so they keep the runtime yt-dlp under per-user LocalAppData
    (mirroring the ffmpeg fallback in _install_ffmpeg_fallback). Portable frozen
    builds and source runs use a bin/ dir beside the app, where they already
    have write access.
    """
    if is_windows_installed_build():
        base_dir = os.path.join(
            os.environ.get("LOCALAPPDATA") or tempfile.gettempdir(), "BlindRSS"
        )
    elif getattr(sys, "frozen", False):
        base_dir = os.path.dirname(os.path.abspath(sys.executable))
    else:
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    return os.path.join(base_dir, "bin")


# yt-dlp runs on the nightly channel everywhere (bundled CLI, runtime CLI
# updates, embedded module). Stable releases trail YouTube's changes by weeks
# (2026-10: stable 2026.08.19 vs nightly 2026.10.10); nightlies carry the
# extractor fixes yt-dlp itself recommends for YouTube.
YTDLP_UPDATE_CHANNEL = "nightly"
YTDLP_LATEST_EXE_URL = (
    "https://github.com/yt-dlp/yt-dlp-nightly-builds/releases/latest/download/yt-dlp.exe"
)
_YTDLP_LATEST_API_URL = "https://api.github.com/repos/yt-dlp/yt-dlp-nightly-builds/releases/latest"


def ytdlp_version(path, timeout=10):
    """Version string reported by a yt-dlp executable, or "" if it won't run."""
    try:
        from core.youtube_fulltext import run_ytdlp

        res = run_ytdlp(
            [path, "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=0x08000000 if platform.system().lower() == "windows" else 0,
            startupinfo=_get_startup_info(),
            timeout=timeout,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if res.returncode == 0:
            return str(res.stdout or "").strip().splitlines()[0].strip() if res.stdout else ""
    except Exception:
        pass
    return ""


def latest_ytdlp_version(timeout=10):
    """Newest published yt-dlp release tag, or "" when GitHub can't be reached.

    Best-effort: an empty result means "don't know", never "up to date".
    """
    try:
        from core import utils

        resp = utils.safe_requests_get(_YTDLP_LATEST_API_URL, timeout=timeout)
        resp.raise_for_status()
        return str((resp.json() or {}).get("tag_name") or "").strip()
    except Exception as e:
        _log(f"Could not query the latest yt-dlp release: {e}")
        return ""


def download_latest_ytdlp(dest_path, works=None):
    """Replace ``dest_path`` with the newest yt-dlp.exe, atomically.

    Downloads beside the target and only swaps it in once the new binary has
    been verified to run, so a failed or truncated download can never leave the
    app without a working yt-dlp.
    """
    staging = f"{dest_path}.new"
    try:
        if not _download_file(YTDLP_LATEST_EXE_URL, staging):
            return False
        if works is not None and not works(staging):
            _log("Downloaded yt-dlp.exe did not run; keeping the existing copy.")
            return False
        os.replace(staging, dest_path)
        return True
    except Exception as e:
        _log(f"Could not install the downloaded yt-dlp: {e}")
        return False
    finally:
        try:
            if os.path.isfile(staging):
                os.remove(staging)
        except Exception:
            pass


def _ytdlp_runtime_pkg_dir():
    """Directory holding the runtime-updated embedded yt_dlp package.

    The embedded yt_dlp module frozen into a release can never self-update, so
    newer versions are downloaded as plain wheels into this writable directory
    and put on sys.path ahead of the bundled copy (see
    prefer_updated_ytdlp_module). Mirrors _ytdlp_runtime_bin_dir: per-user
    LocalAppData for installed builds, beside the app for portable builds.
    """
    if is_windows_installed_build():
        base_dir = os.path.join(
            os.environ.get("LOCALAPPDATA") or tempfile.gettempdir(), "BlindRSS"
        )
    elif getattr(sys, "frozen", False):
        base_dir = os.path.dirname(os.path.abspath(sys.executable))
    else:
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    return os.path.join(base_dir, "yt-dlp-module")


# (distribution name, top-level import package) pairs updated as a set: newer
# yt_dlp releases can require a matching yt_dlp_ejs, so both wheels are fetched
# together rather than letting the fresh module fall back to a stale helper.
_YTDLP_MODULE_PACKAGES = (("yt-dlp", "yt_dlp"), ("yt-dlp-ejs", "yt_dlp_ejs"))
_YTDLP_PKG_VERSION_RE = re.compile(r"__version__\s*=\s*['\"]([^'\"]+)['\"]")


def _ytdlp_version_key(version):
    """Comparable tuple for yt-dlp's date-like versions ("2026.07.04").

    Nightlies read "2026.10.10.233141" from the binary and version.py but
    "2026.10.10.233141.dev0" on PyPI; the ".devN" suffix is dropped so both
    spellings of one build compare equal.
    """
    try:
        text = re.sub(r"\.?dev\d*$", "", str(version or "").strip())
        return tuple(int(p) for p in re.findall(r"\d+", text))
    except Exception:
        return ()


def _read_pkg_version(pkg_path):
    """Version string from an extracted package's version.py, without importing."""
    try:
        with open(os.path.join(pkg_path, "version.py"), "r", encoding="utf-8") as f:
            m = _YTDLP_PKG_VERSION_RE.search(f.read())
            return m.group(1).strip() if m else ""
    except Exception:
        return ""


def _installed_dist_version(dist_name):
    try:
        return str(importlib.metadata.version(dist_name) or "").strip()
    except Exception:
        return ""


def prefer_updated_ytdlp_module():
    """Put a previously downloaded newer yt_dlp package ahead of the bundled one.

    The embedded yt_dlp module is frozen into each release and cannot update
    itself; ensure_ytdlp_module_updated() downloads newer wheels into
    _ytdlp_runtime_pkg_dir() in the background. Call this once at startup,
    BEFORE anything imports yt_dlp (every app import of it is lazy), so the
    newer package wins the first import. Frozen builds only — source checkouts
    upgrade yt-dlp through pip. Fails closed: any problem leaves the bundled
    module in use.
    """
    if not getattr(sys, "frozen", False):
        return False
    try:
        pkg_dir = _ytdlp_runtime_pkg_dir()
        managed = _read_pkg_version(os.path.join(pkg_dir, "yt_dlp"))
        if not managed:
            return False
        bundled = _installed_dist_version("yt-dlp")
        if not bundled:
            _log("Bundled yt_dlp version unknown; keeping the bundled module.")
            return False
        if _ytdlp_version_key(managed) <= _ytdlp_version_key(bundled):
            return False
        if "yt_dlp" in sys.modules:
            return False
        if pkg_dir not in sys.path:
            sys.path.insert(0, pkg_dir)
            importlib.invalidate_caches()
        _log(f"Using runtime-updated yt_dlp {managed} (bundled {bundled}).")
        return True
    except Exception as e:
        _log(f"Could not activate runtime-updated yt_dlp: {e}")
        return False


def _pypi_latest_wheel(dist_name, timeout=15, *, pre=False):
    """(version, wheel URL, sha256) for the latest wheel on PyPI, or None.

    ``pre`` includes pre-releases: yt-dlp publishes its nightlies to PyPI as
    ``.devN`` versions, which ``info.version`` (latest stable) never reports.
    """
    try:
        from core import utils

        resp = utils.safe_requests_get(
            f"https://pypi.org/pypi/{dist_name}/json", timeout=timeout
        )
        resp.raise_for_status()
        data = resp.json() or {}
        version = str((data.get("info") or {}).get("version") or "").strip()
        files = data.get("urls") or []
        if pre:
            def has_wheel(item):
                return any(
                    str(f.get("packagetype") or "") == "bdist_wheel" and not f.get("yanked")
                    for f in (item[1] or [])
                )

            candidates = [item for item in (data.get("releases") or {}).items() if has_wheel(item)]
            if candidates:
                version, files = max(candidates, key=lambda item: _ytdlp_version_key(item[0]))
        for f in files:
            if (
                str(f.get("packagetype") or "") == "bdist_wheel"
                and str(f.get("filename") or "").endswith(".whl")
            ):
                url = str(f.get("url") or "")
                sha = str((f.get("digests") or {}).get("sha256") or "")
                if version and url:
                    return version, url, sha
    except Exception as e:
        _log(f"Could not query PyPI for {dist_name}: {e}")
    return None


def _extract_wheel_package(wheel_path, top_package, dest_dir):
    """Extract only ``top_package/**`` from a wheel zip into dest_dir."""
    prefix = top_package.replace(".", "/") + "/"
    count = 0
    with zipfile.ZipFile(wheel_path) as zf:
        for info in zf.infolist():
            name = str(info.filename or "")
            if not name.startswith(prefix) or name.endswith("/"):
                continue
            rel = os.path.normpath(name)
            if rel.startswith("..") or os.path.isabs(rel):
                continue
            target = os.path.join(dest_dir, rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
            count += 1
    return count


def ensure_ytdlp_module_updated():
    """Background self-update of the embedded yt_dlp module (frozen builds).

    Downloads the newest yt-dlp (and matching yt-dlp-ejs) wheels from PyPI
    into _ytdlp_runtime_pkg_dir(); prefer_updated_ytdlp_module() puts them on
    sys.path at the NEXT startup, so a running process is never disturbed.
    Same throttle semantics as the CLI updater: the 24h marker is only set
    once the update has actually landed (or the module is already current), so
    a failed update retries on the next launch instead of sitting stale.
    """
    if not getattr(sys, "frozen", False):
        return
    if not _should_check_updates("ytdlp_module_update_nightly", mark=False):
        return
    staging = ""
    try:
        pkg_dir = _ytdlp_runtime_pkg_dir()
        # The active version is whichever module would be imported now: the
        # runtime-updated copy when one was activated, else the bundled one.
        active = _installed_dist_version("yt-dlp")
        runtime = _read_pkg_version(os.path.join(pkg_dir, "yt_dlp"))
        if runtime and (
            not active or _ytdlp_version_key(runtime) > _ytdlp_version_key(active)
        ):
            active = runtime
        latest_info = _pypi_latest_wheel("yt-dlp", pre=True)
        if not latest_info:
            return  # "don't know" is never "up to date"; retry next launch
        latest, _url, _sha = latest_info
        if active and _ytdlp_version_key(active) >= _ytdlp_version_key(latest):
            _mark_update_checked("ytdlp_module_update_nightly")
            return
        _log(
            f"Updating embedded yt_dlp module (have {active or 'unknown'}, "
            f"latest {latest})..."
        )
        staging = pkg_dir + ".new"
        shutil.rmtree(staging, ignore_errors=True)
        os.makedirs(staging, exist_ok=True)
        ok = True
        for dist_name, top_pkg in _YTDLP_MODULE_PACKAGES:
            info = latest_info if dist_name == "yt-dlp" else _pypi_latest_wheel(dist_name)
            if not info:
                ok = False
                break
            _ver, url, sha256 = info
            wheel_path = os.path.join(staging, f"{top_pkg}.whl")
            if not _download_file(url, wheel_path):
                ok = False
                break
            if sha256:
                import hashlib

                digest = hashlib.sha256()
                with open(wheel_path, "rb") as f:
                    for chunk in iter(lambda: f.read(1 << 20), b""):
                        digest.update(chunk)
                if digest.hexdigest().lower() != sha256.lower():
                    _log(f"{dist_name} wheel hash mismatch; aborting module update.")
                    ok = False
                    break
            if _extract_wheel_package(wheel_path, top_pkg, staging) <= 0:
                ok = False
                break
            try:
                os.remove(wheel_path)
            except Exception:
                pass
        new_version = _read_pkg_version(os.path.join(staging, "yt_dlp"))
        if ok and _ytdlp_version_key(new_version) != _ytdlp_version_key(latest):
            _log("Extracted yt_dlp version did not match PyPI; aborting module update.")
            ok = False
        if ok:
            try:
                if os.path.isdir(pkg_dir):
                    shutil.rmtree(pkg_dir, ignore_errors=True)
                os.replace(staging, pkg_dir)
                staging = ""
                _log(
                    f"Embedded yt_dlp module updated to {new_version}; "
                    "active next launch."
                )
                _mark_update_checked("ytdlp_module_update_nightly")
            except Exception as e:
                _log(f"Could not install updated yt_dlp module: {e}")
    except Exception as e:
        _log(f"yt_dlp module self-update failed: {e}")
    finally:
        if staging:
            shutil.rmtree(staging, ignore_errors=True)


def _update_managed_ytdlp(local_exe, works):
    """Bring our own yt-dlp copy up to the newest release. True if now current.

    ``yt-dlp --update-to nightly`` is tried first (small patch download), but its exit code is not
    trusted: a copy that cannot replace itself reports success in some cases and
    silently stays behind in others. The version is re-read afterwards and, if
    still not the newest, the full binary is fetched. YouTube breaks extraction
    every few weeks, so "probably updated" is not good enough.
    """
    before = ytdlp_version(local_exe)
    latest = latest_ytdlp_version()

    if latest and before == latest:
        _log(f"yt-dlp is current ({before}).")
        return True

    _log(f"Updating yt-dlp (have {before or 'unknown'}, latest {latest or 'unknown'})...")
    _run_quiet([local_exe, "--update-to", YTDLP_UPDATE_CHANNEL], timeout=300)

    after = ytdlp_version(local_exe)
    if latest and after == latest:
        _log(f"yt-dlp updated to {after}.")
        return True

    # --update-to did not get us there (read-only copy, blocked network, or it lied).
    _log(f"yt-dlp --update-to left version {after or 'unknown'}; downloading the latest build.")
    if not download_latest_ytdlp(local_exe, works=works):
        return False

    final = ytdlp_version(local_exe)
    _log(f"yt-dlp is now {final or 'unknown'}.")
    # Without a known latest we cannot claim success, but a fresh download of
    # "latest" is the best available state, so treat a working binary as current.
    return bool(final) and (not latest or final == latest)


# The yt-dlp.exe _ensure_yt_dlp_cli ran successfully and keeps updated: the
# _ytdlp_runtime_bin_dir() copy (%LOCALAPPDATA%\BlindRSS\bin for installed
# builds, <repo>\bin for source runs) or a portable build's bundled copy.
# _find_executable_path prefers it over PATH.
_managed_ytdlp_exe = None


def _ensure_yt_dlp_cli():
    """Throttled update/install of yt-dlp binary. Prioritizes working version."""
    global _managed_ytdlp_exe
    if platform.system().lower() != "windows":
        return

    bin_dir = _ytdlp_runtime_bin_dir()
    os.makedirs(bin_dir, exist_ok=True)
    local_exe = os.path.join(bin_dir, "yt-dlp.exe")

    def works(path):
        try:
            from core.youtube_fulltext import run_ytdlp

            res = run_ytdlp(
                [path, "--version"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                creationflags=0x08000000,
                startupinfo=_get_startup_info(),
                timeout=5
            )
            return res.returncode == 0
        except:
            return False

    # Check for working yt-dlp
    exe = None
    # The copy we own and may overwrite. Anything else (a system/PATH install)
    # only ever gets offered "--update-to nightly".
    managed_exes = {local_exe}

    # 0. Bundled copy shipped with the app (sys._MEIPASS/bin/yt-dlp.exe).
    bundled_exe = None
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled_bin = os.path.join(sys._MEIPASS, "bin")
        candidate = os.path.join(bundled_bin, "yt-dlp.exe")
        if os.path.isfile(candidate) and works(candidate):
            bundled_exe = candidate
            if not is_windows_installed_build():
                # Portable builds run from a writable folder, so the bundled copy
                # is ours to update. It used to be used as-is and never touched,
                # which pinned portable installs to whatever shipped in the
                # release — months stale, and YouTube extraction breaks fast.
                _log(f"Using bundled yt-dlp at {candidate}")
                current_path = os.environ.get("PATH", "")
                if bundled_bin not in current_path:
                    os.environ["PATH"] = os.pathsep.join([bundled_bin, current_path])
                managed_exes.add(candidate)
                exe = candidate
            else:
                # Installed (Program Files) builds can't write to the bundled copy, so
                # seed a writable per-user copy from it and manage/update that instead.
                if not (os.path.isfile(local_exe) and works(local_exe)):
                    try:
                        shutil.copy2(candidate, local_exe)
                        _log(f"Seeded writable yt-dlp copy at {local_exe}")
                    except Exception as e:
                        _log(f"Could not seed writable yt-dlp copy: {e}")

    if exe:
        pass  # portable bundled copy, handled by the shared update block below
    elif os.path.isfile(local_exe) and works(local_exe):
        exe = local_exe
        _log(f"Using local yt-dlp at {exe}")
    elif bundled_exe:
        # Writable copy unavailable (seeding failed); fall back to the read-only
        # bundled copy so playback still works -- just without runtime self-update.
        _log(f"Using bundled yt-dlp at {bundled_exe}")
        bundled_bin = os.path.dirname(bundled_exe)
        current_path = os.environ.get("PATH", "")
        if bundled_bin not in current_path:
            os.environ["PATH"] = os.pathsep.join([bundled_bin, current_path])
        return
    else:
        system_exe = shutil.which("yt-dlp") or shutil.which("yt-dlp.exe")
        if system_exe and works(system_exe):
            exe = system_exe
            _log(f"Using system yt-dlp at {exe}")

    if exe:
        if exe in managed_exes:
            # Before the update below (up to minutes): lookups meanwhile must
            # not fall back to PATH. An in-place update keeps this path.
            _managed_ytdlp_exe = exe
        # Only start the 24h throttle once the update has actually landed, so a
        # copy that fails to update retries on the next launch instead of
        # sitting stale for a day at a time (which is how it fell a month
        # behind and started failing YouTube extraction outright).
        if _should_check_updates("ytdlp_cli_update_nightly", mark=False):
            if exe in managed_exes:
                if _update_managed_ytdlp(exe, works):
                    _mark_update_checked("ytdlp_cli_update_nightly")
            else:
                # Someone else's yt-dlp (system/PATH install): offer --update-to but never
                # overwrite a binary we do not manage.
                _log("Updating system yt-dlp CLI...")
                if _run_quiet([exe, "--update-to", YTDLP_UPDATE_CHANNEL], timeout=300) == 0:
                    _mark_update_checked("ytdlp_cli_update_nightly")
        # When using our own managed copy, make sure its bin dir is searched first.
        if exe == local_exe:
            current = os.environ.get("PATH", "")
            if bin_dir not in current.split(os.pathsep):
                os.environ["PATH"] = os.pathsep.join([bin_dir, current])
        _add_bin_to_user_path(bin_dir)
        return

    # Download if missing
    _log("No working yt-dlp CLI found. Downloading standalone...")
    try:
        if not _download_file(YTDLP_LATEST_EXE_URL, local_exe):
            raise RuntimeError("yt-dlp download failed")
        _log(f"Downloaded yt-dlp to {local_exe}")
    except Exception as e:
        _log(f"Failed to download yt-dlp: {e}")
        return
    if works(local_exe):
        _managed_ytdlp_exe = local_exe
    
    current = os.environ.get("PATH", "")
    if bin_dir not in current.split(os.pathsep):
        os.environ["PATH"] = os.pathsep.join([bin_dir, current])
    _add_bin_to_user_path(bin_dir)

def _add_bin_to_user_path(bin_dir):
    """Persist bin_dir to user PATH."""
    try:
        if platform.system().lower() != "windows":
            return
        if winreg is None:
            return
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment", 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
            try:
                existing, type_id = winreg.QueryValueEx(key, "PATH")
            except Exception:
                existing = ""
                type_id = winreg.REG_EXPAND_SZ

            # Windows PATH separator is always ';' — do not use os.pathsep,
            # which is ':' on POSIX and would corrupt the registry value if
            # this code path is ever driven from a non-Windows host.
            existing_parts = [p for p in str(existing).split(";") if p]
            norm_existing = {_normalize_path_entry(p) for p in existing_parts}
            norm_bin = _normalize_path_entry(bin_dir)

            if norm_bin in norm_existing:
                return

            # Append to end
            new_path_str = ";".join(existing_parts + [str(bin_dir)])
            
            # Preserve type if it was REG_SZ, otherwise default to REG_EXPAND_SZ
            if type_id not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
                type_id = winreg.REG_EXPAND_SZ

            winreg.SetValueEx(key, "PATH", 0, type_id, new_path_str)
            _log(f"Added {bin_dir} to user PATH registry.")
            _broadcast_env_change()
    except Exception as e:
        _log(f"Failed to add to user PATH registry: {e}")

def check_and_install_dependencies():
    """Main dependency check entry point."""
    _log("--- Dependency Check Started ---")
    if getattr(sys, "frozen", False):
        _maybe_add_windows_path()
        _ensure_yt_dlp_cli()
        try: ensure_ytdlp_module_updated()
        except: pass
        try: ensure_media_tools()
        except: pass
        _log("--- Dependency Check Finished (Frozen) ---")
        return

    required = {
        'yt-dlp', 'wxpython', 'feedparser', 'requests', 'beautifulsoup4',
        'python-dateutil', 'mutagen', 'python-vlc',
        'pychromecast', 'async-upnp-client', 'pyatv', 'trafilatura',
        'webrtcvad', 'brotli', 'html5lib', 'lxml', 'packaging'
    }

    def _canon(name):
        return (name or "").lower().replace("_", "-")

    # Distributions that satisfy another required name (e.g. webrtcvad-wheels ships the `webrtcvad` module).
    equivalents = {
        'webrtcvad-wheels': 'webrtcvad',
    }

    installed = set()
    for d in importlib.metadata.distributions():
        raw = d.metadata.get("Name") or d.name
        if not raw:
            continue
        canon = _canon(raw)
        installed.add(canon)
        if canon in equivalents:
            installed.add(equivalents[canon])

    missing = {pkg for pkg in required if _canon(pkg) not in installed}

    if missing:
        _log(f"Missing pip packages: {missing}. Installing...")
        try:
            creationflags = 0
            if platform.system().lower() == "windows":
                creationflags = 0x08000000
            subprocess.check_call(
                [sys.executable, '-m', 'pip', 'install', '--quiet', '--no-python-version-warning', *missing],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                creationflags=creationflags, startupinfo=_get_startup_info()
            )
            _log("Pip install successful.")
        except Exception as e:
            _log(f"Pip install failed: {e}")

    if _should_check_updates("pip_upgrade"):
        _log("Checking for pip self-upgrade...")
        try:
            creationflags = 0
            if platform.system().lower() == "windows":
                creationflags = 0x08000000
            subprocess.check_call(
                [sys.executable, '-m', 'pip', 'install', '--upgrade', '--quiet', 'pip'],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                creationflags=creationflags, startupinfo=_get_startup_info()
            )
        except: pass

    if _should_check_updates("ytdlp_pip_upgrade"):
        _log("Checking for yt-dlp pip upgrade...")
        try:
            creationflags = 0
            if platform.system().lower() == "windows":
                creationflags = 0x08000000
            subprocess.check_call(
                [sys.executable, '-m', 'pip', 'install', '--upgrade', '--quiet', '--no-python-version-warning', 'yt-dlp'],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                creationflags=creationflags, startupinfo=_get_startup_info()
            )
        except: pass

    try: ensure_media_tools()
    except: pass
    try: _ensure_yt_dlp_cli()
    except: pass
    _log("--- Dependency Check Finished ---")
