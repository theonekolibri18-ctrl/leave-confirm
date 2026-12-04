"""Optimierungen mit vollständigem Backup.

Jede Änderung merkt sich vor dem ersten Anwenden den Originalzustand in
%APPDATA%\\KolibriTools\\backup.json. "Rückgängig" stellt exakt diesen Zustand
wieder her. Sicherheitsfunktionen (Defender, Updates, Firewall, UAC, Secure Boot)
werden nie angefasst.
"""

from __future__ import annotations

import ctypes
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from .winutil import IS_WIN, KINDS, data_dir, reg_delete, reg_get, reg_set, run


class TweakError(Exception):
    pass


# --- Backup -------------------------------------------------------------------------

def _enc(v):
    if isinstance(v, (bytes, bytearray)):
        return {"__hex__": bytes(v).hex()}
    return v


def _dec(v):
    if isinstance(v, dict) and "__hex__" in v:
        return bytes.fromhex(v["__hex__"])
    return v


class BackupStore:
    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path) if path else data_dir() / "backup.json"
        try:
            self.data = json.loads(self.path.read_text("utf-8"))
        except Exception:
            self.data = {}

    def has(self, key: str) -> bool:
        return key in self.data

    def get(self, key: str):
        return self.data.get(key)

    def put(self, key: str, value) -> None:
        self.data[key] = value
        self.save()

    def pop(self, key: str):
        v = self.data.pop(key, None)
        self.save()
        return v

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), "utf-8")
        os.replace(tmp, self.path)


# --- Tweaks -------------------------------------------------------------------------

@dataclass
class V:
    hive: str
    path: str
    name: str
    kind: str  # dword | sz
    value: object


@dataclass
class Tweak:
    id: str
    title: str
    desc: str
    admin: bool = False
    restart: Optional[str] = None  # "Neustart" | "Neu anmelden"
    recommended: bool = True

    def is_applied(self, store: BackupStore) -> bool:
        raise NotImplementedError

    def apply(self, store: BackupStore) -> None:
        raise NotImplementedError

    def revert(self, store: BackupStore) -> bool:
        raise NotImplementedError


def _perm(fn):
    def wrap(*a, **kw):
        try:
            return fn(*a, **kw)
        except PermissionError as e:
            raise TweakError("Dafür braucht Kolibri Tools Administratorrechte.") from e
    return wrap


@dataclass
class RegTweak(Tweak):
    values: list = field(default_factory=list)
    after: Optional[Callable[[], None]] = None

    def is_applied(self, store: BackupStore) -> bool:
        if not IS_WIN:
            return False
        for v in self.values:
            ok, _typ, cur = reg_get(v.hive, v.path, v.name)
            if not ok:
                return False
            if v.kind == "dword":
                if not isinstance(cur, int) or cur != v.value:
                    return False
            elif str(cur) != str(v.value):
                return False
        return True

    @_perm
    def apply(self, store: BackupStore) -> None:
        if not IS_WIN:
            raise TweakError("Nur unter Windows verfügbar.")
        if not store.has(self.id):
            snap = []
            for v in self.values:
                ok, typ, cur = reg_get(v.hive, v.path, v.name)
                snap.append({"hive": v.hive, "path": v.path, "name": v.name,
                             "existed": ok, "type": typ, "value": _enc(cur)})
            store.put(self.id, {"values": snap})
        for v in self.values:
            reg_set(v.hive, v.path, v.name, KINDS[v.kind], v.value)
        if self.after:
            self.after()

    @_perm
    def revert(self, store: BackupStore) -> bool:
        snap = store.get(self.id)
        if not snap:
            return False
        for s in snap["values"]:
            if s["existed"]:
                reg_set(s["hive"], s["path"], s["name"], s["type"], _dec(s["value"]))
            else:
                reg_delete(s["hive"], s["path"], s["name"])
        store.pop(self.id)
        if self.after:
            self.after()
        return True


GUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
HIGH_PERF = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
ULTIMATE = "e9a42b02-d5df-448d-aa00-03f14749eb61"


def active_scheme() -> Optional[str]:
    _rc, out, _ = run(["powercfg", "/getactivescheme"])
    m = GUID_RE.search(out)
    return m.group(0).lower() if m else None


def _schemes() -> set[str]:
    _rc, out, _ = run(["powercfg", "/list"])
    return {g.lower() for g in GUID_RE.findall(out)}


@dataclass
class PowerPlanTweak(Tweak):
    def is_applied(self, store: BackupStore) -> bool:
        if not IS_WIN:
            return False
        a = active_scheme()
        created = (store.get(self.id) or {}).get("created")
        return a is not None and (a in (HIGH_PERF, ULTIMATE) or a == created)

    def apply(self, store: BackupStore) -> None:
        if not IS_WIN:
            raise TweakError("Nur unter Windows verfügbar.")
        prev = active_scheme()
        if not prev:
            raise TweakError("Der aktuelle Energieplan konnte nicht gelesen werden.")
        snap = store.get(self.id) or {"prev": prev, "created": None}
        rc, _, _ = run(["powercfg", "/setactive", HIGH_PERF])
        if rc == 0 and active_scheme() == HIGH_PERF:
            store.put(self.id, snap)
            return
        created = snap.get("created")
        if not created or created not in _schemes():
            rc, out, _ = run(["powercfg", "-duplicatescheme", ULTIMATE])
            guids = [g.lower() for g in GUID_RE.findall(out) if g.lower() != ULTIMATE]
            if rc != 0 or not guids:
                raise TweakError("Dein PC bietet keinen Höchstleistungs-Plan an "
                                 "(typisch bei manchen Laptops mit Modern Standby).")
            created = guids[0]
        rc, _, _ = run(["powercfg", "/setactive", created])
        if rc != 0:
            raise TweakError("Der Energieplan konnte nicht aktiviert werden.")
        snap["created"] = created
        store.put(self.id, snap)

    def revert(self, store: BackupStore) -> bool:
        snap = store.get(self.id)
        if not snap:
            return False
        run(["powercfg", "/setactive", snap["prev"]])
        c = snap.get("created")
        if c and c != snap["prev"]:
            run(["powercfg", "/delete", c])
        store.pop(self.id)
        return True


# --- Live-Übernahme ohne Neustart ----------------------------------------------------

def _mouse_live() -> None:
    if not IS_WIN:
        return

    def g(name: str, default: int) -> int:
        ok, _t, v = reg_get("HKCU", r"Control Panel\Mouse", name)
        try:
            return int(v) if ok else default
        except (TypeError, ValueError):
            return default

    arr = (ctypes.c_int * 3)(g("MouseThreshold1", 6), g("MouseThreshold2", 10), g("MouseSpeed", 1))
    ctypes.windll.user32.SystemParametersInfoW(0x0004, 0, arr, 0x01 | 0x02)  # SPI_SETMOUSE


def _broadcast(area: str) -> Callable[[], None]:
    def fn() -> None:
        if not IS_WIN:
            return
        res = ctypes.c_size_t()
        ctypes.windll.user32.SendMessageTimeoutW(
            0xFFFF, 0x001A, 0, ctypes.c_wchar_p(area), 0x0002, 1000, ctypes.byref(res))
    return fn


CDM = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
MOUSE = r"Control Panel\Mouse"

TWEAKS: list[Tweak] = [
    PowerPlanTweak(
        "power", "Energieplan: Höchstleistung",
        "Die CPU taktet nicht mehr ständig herunter, dadurch gibt es weniger Mikroruckler. "
        "Am Laptop bedeutet das mehr Stromverbrauch und Wärme."),
    RegTweak(
        "gamemode", "Spielmodus an",
        "Windows gibt dem Spiel Vorrang und verschiebt Updates und Neustarts, solange du spielst.",
        values=[V("HKCU", r"Software\Microsoft\GameBar", "AutoGameModeEnabled", "dword", 1),
                V("HKCU", r"Software\Microsoft\GameBar", "AllowAutoGameMode", "dword", 1)]),
    RegTweak(
        "gamedvr", "Hintergrundaufnahme aus",
        "Die Xbox Game Bar zeichnet nicht mehr dauerhaft im Hintergrund auf. Das spart GPU-Leistung, "
        "die Game Bar selbst bleibt erhalten.",
        restart="Neu anmelden",
        values=[V("HKCU", r"System\GameConfigStore", "GameDVR_Enabled", "dword", 0),
                V("HKCU", r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled", "dword", 0)]),
    RegTweak(
        "mouse", "Mausbeschleunigung aus",
        "Schaltet „Zeigerbeschleunigung verbessern“ ab: Gleiche Handbewegung ergibt immer die gleiche "
        "Strecke. Wichtig für konstantes Aim.",
        values=[V("HKCU", MOUSE, "MouseSpeed", "sz", "0"),
                V("HKCU", MOUSE, "MouseThreshold1", "sz", "0"),
                V("HKCU", MOUSE, "MouseThreshold2", "sz", "0")],
        after=_mouse_live),
    RegTweak(
        "hags", "GPU-Planung durch Hardware",
        "Offizielle Windows-Einstellung: Die Grafikkarte verwaltet ihren Speicher selbst. "
        "Auf neueren Nvidia-Karten etwas weniger Latenz.",
        admin=True, restart="Neustart",
        values=[V("HKLM", r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers", "HwSchMode", "dword", 2)]),
    RegTweak(
        "bgapps", "Hintergrund-Apps aus",
        "Store-Apps laufen nicht mehr heimlich im Hintergrund weiter. Normale Programme wie Discord "
        "oder Steam sind nicht betroffen.",
        values=[V("HKCU", r"Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications",
                  "GlobalUserDisabled", "dword", 1),
                V("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Search",
                  "BackgroundAppGlobalToggle", "dword", 0)]),
    RegTweak(
        "suggestions", "Werbe-Apps & Vorschläge aus",
        "Windows installiert keine Werbe-Apps mehr automatisch und zeigt keine Vorschläge im Startmenü.",
        values=[V("HKCU", CDM, "SilentInstalledAppsEnabled", "dword", 0),
                V("HKCU", CDM, "SystemPaneSuggestionsEnabled", "dword", 0),
                V("HKCU", CDM, "SubscribedContent-338388Enabled", "dword", 0),
                V("HKCU", CDM, "SubscribedContent-338389Enabled", "dword", 0),
                V("HKCU", CDM, "SubscribedContent-353694Enabled", "dword", 0),
                V("HKCU", CDM, "SubscribedContent-353696Enabled", "dword", 0)]),
    RegTweak(
        "transparency", "Transparenz-Effekte aus",
        "Kleiner Effekt: spart etwas GPU-Leistung auf dem Desktop, Windows sieht dafür etwas schlichter aus.",
        recommended=False,
        values=[V("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                  "EnableTransparency", "dword", 0)],
        after=_broadcast("ImmersiveColorSet")),
]
