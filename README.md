# Kolibri Tools

Performance-Werkzeuge für Windows 10/11, in einer App.

## Starten

1. ZIP entpacken (z. B. nach `C:\Tools\KolibriTools`).
2. `KolibriTools.exe` doppelklicken und die Admin-Abfrage mit **Ja** bestätigen.
   Adminrechte braucht die App für den Energieplan, die GPU-Planung und den Windows-Temp-Ordner.
3. Falls Windows SmartScreen meckert („Der Computer wurde durch Windows geschützt“):
   **Weitere Informationen → Trotzdem ausführen**. Das passiert bei selbst gebauten Programmen ohne
   gekaufte Signatur.

Den ganzen Ordner zusammenlassen, die .exe braucht die Dateien daneben.

## Was die App kann

**Monitor**: CPU, Grafikkarte (Nvidia: Auslastung, Temperatur, VRAM, Watt), RAM und Netzwerk live,
dazu die Programme, die gerade am meisten CPU und RAM fressen. Pausiert automatisch, wenn du den
Tab wechselst.

**Optimierer**
- *Tweaks*: Höchstleistungs-Energieplan, Spielmodus, Hintergrundaufnahme aus, Mausbeschleunigung aus,
  GPU-Planung durch Hardware, Hintergrund-Apps aus, Werbe-Apps aus, Transparenz aus.
  Vor jeder Änderung wird der alte Zustand in `%APPDATA%\KolibriTools\backup.json` gesichert.
  **Alles rückgängig** stellt exakt den Originalzustand wieder her.
- *Autostart*: Programme beim Windows-Start an/aus, genau wie im Task-Manager. Es wird nichts gelöscht.
- *Bloatware*: vorinstallierte Werbe-Apps (Candy Crush, Clipchamp, News …) entfernen.
  Über den Microsoft Store jederzeit wieder installierbar.

**Cleaner**: Temp-Dateien, Browser- und Discord-Cache, Absturzberichte, optional Shader-Cache,
Papierkorb und alte Installer aus dem Downloads-Ordner (die landen im Papierkorb).

## Was die App absichtlich NICHT macht

- Windows Defender, Updates, Firewall, UAC oder Secure Boot abschalten
- in Spiele eingreifen (kein Injizieren, kein Overlay), also kein Problem mit Vanguard/Anti-Cheat
- „Registry-Cleaner“ oder falsche „FPS-Boost“-Versprechen

## Selbst bauen

```
pip install -r requirements.txt pyinstaller
python run_kolibri.py                       # direkt starten
python run_kolibri.py --selftest            # Prüfung ohne Änderungen
pyinstaller build/kolibri_tools.spec --noconfirm
```

GitHub Actions baut bei jedem Push auf `kolibri-tools` automatisch die .exe als Release.
