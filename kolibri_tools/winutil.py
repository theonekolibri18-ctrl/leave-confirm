"""Kleine Helfer: Admin-Check, versteckte Prozesse, Registry, Formatierung, Pfade."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from pathlib import Path

IS_WIN = sys.platform == "win32"

if IS_WIN:
    import winreg

    HIVES = {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE}
    KINDS = {"dword": winreg.REG_DWORD, "sz": winreg.REG_SZ, "binary": winreg.REG_BINARY}
else:  # erlaubt Entwicklung/Screenshots unter Linux
    winreg = None
    HIVES = {}
    KINDS = {}

CREATE_NO_WINDOW = 0x08000000


def is_admin() -> bool:
    if not IS_WIN:
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def run(args: list[str], timeout: int = 60) -> tuple[int, str, str]:
    """Startet ein Programm ohne Konsolenfenster und gibt (code, stdout, stderr) zurück."""
    kw = {"creationflags": CREATE_NO_WINDOW} if IS_WIN else {}
    try:
        p = subprocess.run(
            args, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, **kw,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "", str(e)
    return p.returncode, p.stdout or "", p.stderr or ""


def run_ps(script: str, timeout: int = 180) -> tuple[int, str, str]:
    prefix = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;$ProgressPreference='SilentlyContinue';"
    return run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", prefix + script],
        timeout=timeout,
    )


# --- Registry ---------------------------------------------------------------------

def _access(write: bool) -> int:
    base = (winreg.KEY_READ | winreg.KEY_WRITE) if write else winreg.KEY_READ
    return base | winreg.KEY_WOW64_64KEY


def reg_get(hive: str, path: str, name: str):
    """-> (existiert, typ, wert)"""
    if not IS_WIN:
        return False, None, None
    try:
        with winreg.OpenKey(HIVES[hive], path, 0, _access(False)) as k:
            val, typ = winreg.QueryValueEx(k, name)
            return True, typ, val
    except OSError:
        return False, None, None


def reg_set(hive: str, path: str, name: str, typ: int, value) -> None:
    with winreg.CreateKeyEx(HIVES[hive], path, 0, _access(True)) as k:
        winreg.SetValueEx(k, name, 0, typ, value)


def reg_delete(hive: str, path: str, name: str) -> None:
    try:
        with winreg.OpenKey(HIVES[hive], path, 0, _access(True)) as k:
            winreg.DeleteValue(k, name)
    except FileNotFoundError:
        pass


def reg_values(hive: str, path: str) -> list[tuple[str, object, int]]:
    out: list[tuple[str, object, int]] = []
    if not IS_WIN:
        return out
    try:
        with winreg.OpenKey(HIVES[hive], path, 0, _access(False)) as k:
            i = 0
            while True:
                try:
                    out.append(winreg.EnumValue(k, i))
                except OSError:
                    break
                i += 1
    except OSError:
        pass
    return out


# --- Formatierung -------------------------------------------------------------------

def de(x: float, digits: int = 1) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


def fmt_bytes(n: float) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            if unit in ("B", "KB"):
                return f"{n:.0f} {unit}"
            return f"{de(n, 1)} {unit}"
        n /= 1024
    return f"{n} B"


def fmt_rate(bytes_per_s: float) -> str:
    mbit = bytes_per_s * 8 / 1_000_000
    if mbit < 1:
        return f"{de(bytes_per_s * 8 / 1000, 0)} kbit/s"
    return f"{de(mbit, 1)} Mbit/s"


# --- Pfade --------------------------------------------------------------------------

def data_dir() -> Path:
    base = os.environ.get("APPDATA") if IS_WIN else None
    p = Path(base) / "KolibriTools" if base else Path.home() / ".kolibri-tools"
    p.mkdir(parents=True, exist_ok=True)
    return p


def resource(*parts: str) -> str:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "kolibri_tools", *parts)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), *parts)
