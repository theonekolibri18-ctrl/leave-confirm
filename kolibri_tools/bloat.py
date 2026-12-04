"""Vorinstallierte Werbe- und Zusatz-Apps finden und entfernen.

Nur Apps aus dieser festen Liste werden angeboten. Store, Fotos, Rechner,
Terminal, Xbox-Apps (für Game Pass/Game Bar) und alles Sicherheitsrelevante
stehen bewusst nicht drauf. Entfernte Apps lassen sich über den Microsoft
Store wieder installieren.
"""

from __future__ import annotations

import json

from .winutil import IS_WIN, run_ps

BLOAT: dict[str, str] = {
    "Microsoft.BingNews": "Microsoft News",
    "Microsoft.BingWeather": "Wetter",
    "Microsoft.BingSearch": "Bing-Suche",
    "Microsoft.GetHelp": "Hilfe anfordern",
    "Microsoft.Getstarted": "Tipps",
    "Microsoft.MicrosoftSolitaireCollection": "Solitaire Collection",
    "Microsoft.People": "Kontakte",
    "Microsoft.WindowsFeedbackHub": "Feedback-Hub",
    "Microsoft.WindowsMaps": "Karten",
    "Microsoft.ZuneVideo": "Filme & TV",
    "Clipchamp.Clipchamp": "Clipchamp (Video-Editor)",
    "Microsoft.MicrosoftOfficeHub": "Microsoft 365 (Office-Werbung)",
    "Microsoft.Todos": "Microsoft To Do",
    "Microsoft.PowerAutomateDesktop": "Power Automate",
    "MicrosoftTeams": "Teams (privat, alt)",
    "MSTeams": "Teams (privat)",
    "Microsoft.549981C3F5F10": "Cortana",
    "Microsoft.Windows.DevHome": "Dev Home",
    "Microsoft.MixedReality.Portal": "Mixed-Reality-Portal",
    "Microsoft.SkypeApp": "Skype",
    "Microsoft.Microsoft3DViewer": "3D-Viewer",
    "king.com.CandyCrushSaga": "Candy Crush Saga",
    "king.com.CandyCrushSodaSaga": "Candy Crush Soda Saga",
}


def scan() -> list[tuple[str, str]]:
    """Installierte Apps aus der Liste -> [(paketname, anzeigename)]."""
    if not IS_WIN:
        return []
    rc, out, err = run_ps("Get-AppxPackage | Select-Object -ExpandProperty Name | ConvertTo-Json -Compress")
    if rc != 0:
        raise RuntimeError(err.strip() or "Get-AppxPackage fehlgeschlagen")
    try:
        names = json.loads(out.strip() or "[]")
    except json.JSONDecodeError:
        names = []
    if isinstance(names, str):
        names = [names]
    installed = set(names)
    return [(n, BLOAT[n]) for n in BLOAT if n in installed]


def remove(name: str) -> tuple[bool, str]:
    if name not in BLOAT:  # nur bekannte Namen, nie freie Eingaben
        return False, "unbekannte App"
    rc, _out, err = run_ps(f"Get-AppxPackage -Name '{name}' | Remove-AppxPackage -ErrorAction Stop")
    return rc == 0, err.strip()
