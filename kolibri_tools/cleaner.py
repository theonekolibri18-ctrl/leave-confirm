"""Aufräumen: Temp-Dateien, Caches, Absturzberichte, Papierkorb, alte Installer.

Sicherheitsregeln:
- nur feste, bekannte Ordner; fehlt eine Umgebungsvariable, wird das Ziel übersprungen
- Verknüpfungen/Junctions werden nie betreten oder gelöscht
- gesperrte Dateien (in Benutzung) werden übersprungen
- Installer aus Downloads landen im Papierkorb, nicht endgültig gelöscht
"""

from __future__ import annotations

import ctypes
import glob
import os
import re
import stat
import time
from dataclasses import dataclass, field
from pathlib import Path

import psutil

from .winutil import IS_WIN, reg_get

FILE_ATTRIBUTE_REPARSE_POINT = 0x400
_VAR = re.compile(r"%([^%]+)%")


def _expand(pattern: str) -> str | None:
    missing = False

    def sub(m: re.Match) -> str:
        nonlocal missing
        v = os.environ.get(m.group(1), "")
        if not v or not os.path.isabs(v):
            missing = True
            return ""
        return glob.escape(v)

    out = _VAR.sub(sub, pattern)
    return None if missing else out


def _forbidden() -> set[str]:
    keys = ("USERPROFILE", "SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData",
            "APPDATA", "LOCALAPPDATA", "SystemDrive", "HOME")
    out = set()
    for k in keys:
        v = os.environ.get(k)
        if v:
            out.add(os.path.normcase(os.path.normpath(v)))
    return out


def _safe_root(p: str) -> bool:
    p = os.path.normpath(p)
    if not os.path.isabs(p) or len(Path(p).parts) < 3:
        return False
    if os.path.normcase(p) in _forbidden():
        return False
    try:
        st = os.stat(p, follow_symlinks=False)
        if getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT or stat.S_ISLNK(st.st_mode):
            return False
    except OSError:
        return False
    return True


def _is_reparse(entry: os.DirEntry) -> bool:
    try:
        if entry.is_symlink():
            return True
        st = entry.stat(follow_symlinks=False)
        return bool(getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT)
    except OSError:
        return True


def _collect(root: str):
    """-> (dateien[(pfad, größe, mtime)], ordner[pfad]) ohne Links zu folgen."""
    files, dirs = [], []
    stack = [root]
    while stack:
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError:
            continue
        with it:
            for e in it:
                if _is_reparse(e):
                    continue
                try:
                    if e.is_dir(follow_symlinks=False):
                        dirs.append(e.path)
                        stack.append(e.path)
                    elif e.is_file(follow_symlinks=False):
                        st = e.stat(follow_symlinks=False)
                        files.append((e.path, st.st_size, st.st_mtime))
                except OSError:
                    continue
    return files, dirs


@dataclass
class Target:
    id: str
    name: str
    desc: str
    patterns: list = field(default_factory=list)
    min_age_h: float = 0
    default: bool = True
    kind: str = "dirs"  # dirs | recycle | installers

    def roots(self) -> list[str]:
        out = set()
        for pat in self.patterns:
            p = _expand(pat)
            if not p:
                continue
            for r in glob.glob(p):
                if os.path.isdir(r) and _safe_root(r):
                    out.add(os.path.normpath(r))
        return sorted(out)


@dataclass
class ScanResult:
    bytes: int = 0
    files: int = 0


@dataclass
class CleanResult:
    freed: int = 0
    deleted: int = 0
    skipped: int = 0


# --- Papierkorb & Downloads ----------------------------------------------------------

class _SHQUERYRBINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint32), ("i64Size", ctypes.c_int64), ("i64NumItems", ctypes.c_int64)]


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("wFunc", ctypes.c_uint), ("pFrom", ctypes.c_wchar_p),
                ("pTo", ctypes.c_wchar_p), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", ctypes.c_int),
                ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", ctypes.c_wchar_p)]


def _recycle_info() -> ScanResult:
    if not IS_WIN:
        return ScanResult()
    info = _SHQUERYRBINFO()
    info.cbSize = ctypes.sizeof(info)
    if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info)) != 0:
        return ScanResult()
    return ScanResult(int(info.i64Size), int(info.i64NumItems))


def _empty_recycle() -> CleanResult:
    before = _recycle_info()
    if IS_WIN and before.files:
        ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x1 | 0x2 | 0x4)
    after = _recycle_info()
    return CleanResult(max(before.bytes - after.bytes, 0), max(before.files - after.files, 0), after.files)


def _to_recycle(path: str) -> bool:
    if not IS_WIN:
        return False
    op = _SHFILEOPSTRUCTW(None, 3, path + "\0", None, 0x40 | 0x10 | 0x4 | 0x400, 0, None, None)
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not op.fAnyOperationsAborted


def downloads_dir() -> str | None:
    if IS_WIN:
        ok, _t, v = reg_get("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
                            "{374DE290-123F-4565-9164-39C4925E467B}")
        if ok and v:
            p = os.path.expandvars(str(v))
            if os.path.isabs(p) and os.path.isdir(p):
                return p
    p = os.path.join(os.path.expanduser("~"), "Downloads")
    return p if os.path.isdir(p) else None


INSTALLER_EXT = (".exe", ".msi", ".msix", ".msixbundle", ".appx", ".appxbundle")


def _installers(min_age_h: float) -> list[tuple[str, int]]:
    d = downloads_dir()
    if not d:
        return []
    now = time.time()
    out = []
    try:
        with os.scandir(d) as it:
            for e in it:
                try:
                    if e.is_file(follow_symlinks=False) and e.name.lower().endswith(INSTALLER_EXT):
                        st = e.stat(follow_symlinks=False)
                        if now - st.st_mtime >= min_age_h * 3600:
                            out.append((e.path, st.st_size))
                except OSError:
                    continue
    except OSError:
        pass
    return out


# --- Scan & Clean --------------------------------------------------------------------

def scan(t: Target) -> ScanResult:
    if t.kind == "recycle":
        return _recycle_info()
    if t.kind == "installers":
        items = _installers(t.min_age_h)
        return ScanResult(sum(s for _p, s in items), len(items))
    res = ScanResult()
    limit = time.time() - t.min_age_h * 3600
    for root in t.roots():
        files, _dirs = _collect(root)
        for _p, size, mtime in files:
            if mtime <= limit:
                res.bytes += size
                res.files += 1
    return res


def clean(t: Target) -> CleanResult:
    if t.kind == "recycle":
        return _empty_recycle()
    if t.kind == "installers":
        r = CleanResult()
        for p, size in _installers(t.min_age_h):
            if _to_recycle(p):
                r.freed += size
                r.deleted += 1
            else:
                r.skipped += 1
        return r
    r = CleanResult()
    limit = time.time() - t.min_age_h * 3600
    for root in t.roots():
        files, dirs = _collect(root)
        for p, size, mtime in files:
            if mtime > limit:
                continue
            try:
                os.remove(p)
            except PermissionError:
                try:
                    os.chmod(p, stat.S_IWRITE)
                    os.remove(p)
                except OSError:
                    r.skipped += 1
                    continue
            except OSError:
                r.skipped += 1
                continue
            r.freed += size
            r.deleted += 1
        for d in sorted(dirs, key=lambda x: x.count(os.sep), reverse=True):
            try:
                os.rmdir(d)  # klappt nur, wenn leer
            except OSError:
                pass
    return r


def drives() -> list[tuple[str, int, int, int]]:
    out = []
    for p in psutil.disk_partitions(all=False):
        if IS_WIN and "fixed" not in p.opts:
            continue
        try:
            u = psutil.disk_usage(p.mountpoint)
        except OSError:
            continue
        if u.total <= 0:
            continue
        out.append((p.mountpoint, u.total, u.used, u.free))
    seen, uniq = set(), []
    for d in out:
        if d[1:] not in seen:
            seen.add(d[1:])
            uniq.append(d)
    return uniq


LA = "%LOCALAPPDATA%"
CHROMIUM = [
    LA + r"\Google\Chrome\User Data",
    LA + r"\Microsoft\Edge\User Data",
    LA + r"\BraveSoftware\Brave-Browser\User Data",
]
BROWSER = [b + "\\*\\" + c for b in CHROMIUM for c in ("Cache", "Code Cache", "GPUCache")] + [
    LA + r"\Opera Software\Opera GX Stable\Cache",
    LA + r"\Opera Software\Opera GX Stable\*\Cache",
    LA + r"\Mozilla\Firefox\Profiles\*\cache2",
]

TARGETS: list[Target] = [
    Target("temp", "Temporäre Dateien",
           "Reste von Installationen und Programmen (älter als 24 Stunden).",
           ["%TEMP%"], min_age_h=24),
    Target("wintemp", "Windows-Temp",
           "Temporäre Systemdateien (älter als 24 Stunden).",
           [r"%SystemRoot%\Temp"], min_age_h=24),
    Target("browser", "Browser-Cache",
           "Zwischenspeicher von Chrome, Edge, Brave, Opera GX und Firefox. Logins und Verlauf bleiben erhalten.",
           BROWSER),
    Target("discord", "Discord-Cache",
           "Bilder und Daten, die Discord zwischenspeichert.",
           [r"%APPDATA%\discord\Cache", r"%APPDATA%\discord\Code Cache", r"%APPDATA%\discord\GPUCache"]),
    Target("dumps", "Absturzberichte",
           "Crash-Dumps und Fehlerberichte von Windows und Programmen.",
           [LA + r"\CrashDumps", r"%ProgramData%\Microsoft\Windows\WER\ReportArchive",
            r"%ProgramData%\Microsoft\Windows\WER\ReportQueue", r"%SystemRoot%\Minidump"]),
    Target("shader", "Shader-Cache (Nvidia/DirectX)",
           "Nur bei Grafikfehlern oder Platzmangel: Spiele bauen den Cache neu auf, "
           "die ersten Runden können kurz ruckeln.",
           [LA + r"\NVIDIA\DXCache", LA + r"\NVIDIA\GLCache", LA + r"\D3DSCache",
            r"%ProgramData%\NVIDIA Corporation\NV_Cache"], default=False),
    Target("recycle", "Papierkorb leeren",
           "Löscht den Inhalt des Papierkorbs endgültig.", default=False, kind="recycle"),
    Target("installers", "Alte Installer in Downloads",
           ".exe- und .msi-Dateien, die älter als 14 Tage sind. Sie landen im Papierkorb, "
           "nicht endgültig gelöscht.", min_age_h=24 * 14, default=False, kind="installers"),
]
