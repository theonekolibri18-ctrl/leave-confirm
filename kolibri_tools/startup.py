"""Autostart-Programme an/aus – genau wie im Task-Manager (über StartupApproved).

Es wird nichts gelöscht: Ausschalten setzt nur das Kennzeichen, das auch der
Task-Manager benutzt. Einschalten macht es wieder rückgängig.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

from .winutil import IS_WIN, reg_get, reg_set, reg_values

APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN32 = r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"
REG_BINARY = 3


@dataclass
class StartupEntry:
    name: str
    command: str
    source: str
    approved_hive: str
    approved_path: str
    enabled: bool
    admin: bool


def _enabled(hive: str, apath: str, name: str) -> bool:
    ok, _t, v = reg_get(hive, apath, name)
    if not ok or not isinstance(v, (bytes, bytearray)) or not v:
        return True
    return v[0] % 2 == 0  # 02/06 = an, 03 = aus


def _startup_folders() -> list[tuple[str, str, str, bool]]:
    out = []
    appdata = os.environ.get("APPDATA")
    progdata = os.environ.get("ProgramData")
    if appdata:
        out.append((os.path.join(appdata, r"Microsoft\Windows\Start Menu\Programs\Startup"),
                    "HKCU", "Autostart-Ordner", False))
    if progdata:
        out.append((os.path.join(progdata, r"Microsoft\Windows\Start Menu\Programs\StartUp"),
                    "HKLM", "Autostart-Ordner (alle)", True))
    return out


def list_entries() -> list[StartupEntry]:
    if not IS_WIN:
        return []
    out: list[StartupEntry] = []
    for hive, path, sub, label in (("HKCU", RUN, "Run", "Benutzer"),
                                   ("HKLM", RUN, "Run", "Alle Benutzer"),
                                   ("HKLM", RUN32, "Run32", "Alle Benutzer (32-Bit)")):
        apath = APPROVED + "\\" + sub
        for name, val, _typ in reg_values(hive, path):
            if not name:
                continue
            out.append(StartupEntry(name, str(val), label, hive, apath,
                                    _enabled(hive, apath, name), hive == "HKLM"))
    for folder, hive, label, admin in _startup_folders():
        apath = APPROVED + r"\StartupFolder"
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for fn in names:
            if fn.lower() == "desktop.ini":
                continue
            out.append(StartupEntry(fn, os.path.join(folder, fn), label, hive, apath,
                                    _enabled(hive, apath, fn), admin))
    out.sort(key=lambda e: e.name.lower())
    return out


def _filetime_now() -> bytes:
    ft = int((time.time() + 11644473600) * 10_000_000)
    return ft.to_bytes(8, "little")


def set_enabled(entry: StartupEntry, on: bool) -> None:
    data = bytes([2, 0, 0, 0]) + bytes(8) if on else bytes([3, 0, 0, 0]) + _filetime_now()
    reg_set(entry.approved_hive, entry.approved_path, entry.name, REG_BINARY, data)
    entry.enabled = on
