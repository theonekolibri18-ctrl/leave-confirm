"""Kolibri Tools – Hauptfenster, Start und Selbsttest."""

from __future__ import annotations

import ctypes
import json
import os
import sys
import tempfile
import time
import traceback

from . import __version__
from .winutil import IS_WIN, is_admin, resource


def _dark_titlebar(win) -> None:
    if not IS_WIN:
        return
    try:
        hwnd = int(win.winId())
        on = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), 4)
        color = ctypes.c_int(0x00191211)  # COLORREF BGR von #111219
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(color), 4)
    except Exception:  # noqa: BLE001
        pass


def make_app():
    from PySide6.QtGui import QFont, QFontDatabase, QIcon
    from PySide6.QtWidgets import QApplication

    from . import theme

    if IS_WIN:
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Kolibri.Tools")
        except Exception:  # noqa: BLE001
            pass
    app = QApplication.instance() or QApplication(sys.argv)
    QFontDatabase.addApplicationFont(resource("assets", "fonts", "Manrope-Variable.ttf"))
    app.setFont(QFont("Manrope", 10))
    app.setStyleSheet(theme.QSS)
    app.setWindowIcon(QIcon(resource("assets", "icon.png")))
    return app


def build_window():
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton,
                                   QStackedWidget, QVBoxLayout, QWidget)

    from . import theme as T
    from .ui.cleaner_page import CleanerPage
    from .ui.monitor_page import MonitorPage
    from .ui.optimizer_page import OptimizerPage
    from .ui.widgets import label, nav_icon

    class MainWindow(QMainWindow):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("Kolibri Tools")
            self.resize(1200, 780)
            self.setMinimumSize(1000, 660)
            root = QWidget()
            root.setObjectName("root")
            h = QHBoxLayout(root)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(0)

            side = QFrame()
            side.setObjectName("sidebar")
            side.setFixedWidth(224)
            sv = QVBoxLayout(side)
            sv.setContentsMargins(16, 22, 16, 16)
            sv.setSpacing(6)
            logo_row = QHBoxLayout()
            logo_row.setSpacing(10)
            pic = QLabel()
            pm = QPixmap(resource("assets", "icon.png"))
            if not pm.isNull():
                pic.setPixmap(pm.scaled(38, 38, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            names = QVBoxLayout()
            names.setSpacing(0)
            names.addWidget(label("Kolibri", "logo"))
            names.addWidget(label("TOOLS", "logosub"))
            logo_row.addWidget(pic)
            logo_row.addLayout(names)
            logo_row.addStretch(1)
            sv.addLayout(logo_row)
            sv.addSpacing(22)

            self.stack = QStackedWidget()
            self.monitor = MonitorPage()
            self.optimizer = OptimizerPage()
            self.cleaner = CleanerPage()
            self.group = QButtonGroup(self)
            for i, (kind, text, page) in enumerate((("monitor", "Monitor", self.monitor),
                                                    ("optimizer", "Optimierer", self.optimizer),
                                                    ("cleaner", "Cleaner", self.cleaner))):
                b = QPushButton("  " + text)
                b.setObjectName("nav")
                b.setCheckable(True)
                b.setIcon(nav_icon(kind))
                b.setIconSize(b.iconSize() * 1.15)
                b.setCursor(Qt.PointingHandCursor)
                self.group.addButton(b, i)
                sv.addWidget(b)
                self.stack.addWidget(page)
            self.group.button(0).setChecked(True)
            self.group.idClicked.connect(self.stack.setCurrentIndex)
            sv.addStretch(1)

            adm = is_admin()
            status = label(("●  Administrator" if adm else "●  Ohne Adminrechte"), "small")
            status.setStyleSheet(f"color: {T.GOOD if adm else T.WARN};")
            if not adm:
                status.setToolTip("Rechtsklick auf Kolibri Tools → Als Administrator ausführen")
            sv.addWidget(status)
            sv.addWidget(label(f"Version {__version__}", "small"))

            h.addWidget(side)
            h.addWidget(self.stack, 1)
            self.setCentralWidget(root)

        def show_page(self, i: int) -> None:
            self.group.button(i).setChecked(True)
            self.stack.setCurrentIndex(i)

        def closeEvent(self, e) -> None:
            self.monitor.shutdown()
            super().closeEvent(e)

    return MainWindow()


# --- Selbsttest (für den Build-Server) -----------------------------------------------

def _wait(app, seconds: float, until=None) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        if until and until():
            break
        time.sleep(0.03)


def selftest(write: bool, shots: str | None) -> int:
    from . import bloat, cleaner, startup
    from .monitor import Sampler
    from .optimizer import TWEAKS, BackupStore, PowerPlanTweak, active_scheme
    from .winutil import reg_delete, reg_get, reg_set

    report = {"version": __version__, "admin": is_admin(), "windows": IS_WIN, "ok": True, "checks": []}

    def check(name, fn):
        try:
            info = fn()
            report["checks"].append({"name": name, "ok": True, "info": info})
        except Exception as e:  # noqa: BLE001
            report["ok"] = False
            report["checks"].append({"name": name, "ok": False, "error": repr(e), "tb": traceback.format_exc()})

    def mon():
        s = Sampler()
        s.sample()
        time.sleep(1.1)
        r = s.sample()
        assert 0 <= r["cpu"] <= 100 and r["ram_total"] > 0
        assert r["procs"]["ram"], "keine Prozesse gefunden"
        return {"cpu_name": s.cpu_name, "gpu": s.gpu_name, "cpu": r["cpu"], "ram_pct": r["ram_pct"],
                "top_ram": [p[0] for p in r["procs"]["ram"][:3]]}

    check("monitor", mon)
    store = BackupStore()
    check("tweak_status", lambda: {t.id: t.is_applied(store) for t in TWEAKS})
    check("startup_list", lambda: [(e.name, e.source, e.enabled) for e in startup.list_entries()])
    if IS_WIN:
        check("bloat_scan", lambda: bloat.scan())
    check("cleaner_scan", lambda: {t.id: {"bytes": cleaner.scan(t).bytes, "roots": t.roots()}
                                   for t in cleaner.TARGETS})
    check("drives", cleaner.drives)

    if write and IS_WIN:
        tmp = tempfile.mkdtemp(prefix="kolibri-selftest-")
        test_store = BackupStore(os.path.join(tmp, "backup.json"))

        def raw(t):
            return [reg_get(v.hive, v.path, v.name) for v in getattr(t, "values", [])]

        def tweak_roundtrip():
            out = {}
            for t in TWEAKS:
                if t.admin and not is_admin():
                    continue
                if isinstance(t, PowerPlanTweak):
                    before = active_scheme()
                    try:
                        t.apply(test_store)
                    except Exception as e:  # noqa: BLE001 – VMs ohne Höchstleistungs-Plan
                        out[t.id] = f"übersprungen: {e}"
                        continue
                    assert t.is_applied(test_store), "power nicht aktiv"
                    t.revert(test_store)
                    assert active_scheme() == before, "Energieplan nicht zurückgesetzt"
                    out[t.id] = "ok"
                    continue
                before = raw(t)
                t.apply(test_store)
                assert t.is_applied(test_store), f"{t.id} nicht angewendet"
                assert test_store.has(t.id)
                t.revert(test_store)
                assert raw(t) == before, f"{t.id}: Registry nicht exakt wiederhergestellt"
                assert not test_store.has(t.id)
                out[t.id] = "ok"
            return out

        def startup_roundtrip():
            run_path = startup.RUN
            reg_set("HKCU", run_path, "KolibriSelftest", 1, r"C:\Windows\notepad.exe")
            try:
                e = next(x for x in startup.list_entries() if x.name == "KolibriSelftest")
                assert e.enabled
                startup.set_enabled(e, False)
                e2 = next(x for x in startup.list_entries() if x.name == "KolibriSelftest")
                assert not e2.enabled, "Ausschalten wirkt nicht"
                startup.set_enabled(e2, True)
                e3 = next(x for x in startup.list_entries() if x.name == "KolibriSelftest")
                assert e3.enabled, "Einschalten wirkt nicht"
            finally:
                reg_delete("HKCU", run_path, "KolibriSelftest")
                reg_delete("HKCU", startup.APPROVED + r"\Run", "KolibriSelftest")
            return "ok"

        def cleaner_sandbox():
            import subprocess

            sb = os.path.join(tmp, "sandbox")
            cache = os.path.join(sb, "cache")
            outside = os.path.join(sb, "outside")
            os.makedirs(os.path.join(cache, "sub", "deep"))
            os.makedirs(outside)
            old = [os.path.join(cache, "a.tmp"), os.path.join(cache, "sub", "deep", "b.tmp")]
            new = os.path.join(cache, "new.tmp")
            keep = os.path.join(outside, "wichtig.txt")
            for p in old + [new, keep]:
                with open(p, "wb") as f:
                    f.write(b"x" * 1000)
            past = time.time() - 3 * 3600
            for p in old:
                os.utime(p, (past, past))
            os.utime(keep, (past, past))
            # Junction im Cache, die nach draußen zeigt – darf NIE durchlaufen werden
            subprocess.run(["cmd", "/c", "mklink", "/J", os.path.join(cache, "link"), outside],
                           capture_output=True, check=True)
            os.environ["KOLIBRI_SANDBOX"] = sb
            t = cleaner.Target("sb", "Sandbox", "", [r"%KOLIBRI_SANDBOX%\cache"], min_age_h=1)
            assert t.roots() == [os.path.normpath(cache)], t.roots()
            s = cleaner.scan(t)
            assert s.files == 2 and s.bytes == 2000, s
            r = cleaner.clean(t)
            assert r.deleted == 2, r
            assert not any(os.path.exists(p) for p in old), "alte Dateien noch da"
            assert os.path.exists(new), "neue Datei wurde gelöscht"
            assert os.path.exists(keep), "Datei hinter Junction wurde gelöscht!"
            bad = cleaner.Target("bad", "", "", [r"%KOLIBRI_DOES_NOT_EXIST%\x"])
            assert bad.roots() == [], "fehlende Variable darf nichts auflösen"
            return "ok"

        check("tweak_roundtrip", tweak_roundtrip)
        check("startup_roundtrip", startup_roundtrip)
        check("cleaner_sandbox", cleaner_sandbox)

    if shots:
        def screenshots():
            os.makedirs(shots, exist_ok=True)
            app = make_app()
            win = build_window()
            win.show()
            _dark_titlebar(win)
            files = []
            for i, name in enumerate(("monitor", "optimizer", "cleaner")):
                win.show_page(i)
                _wait(app, 3.5 if i == 0 else 6.0)
                path = os.path.join(shots, f"{i + 1}-{name}.png")
                win.grab().save(path)
                files.append(path)
            if i == 2:
                win.optimizer.group.button(1).click()
                win.show_page(1)
                _wait(app, 3.0)
                p = os.path.join(shots, "4-autostart.png")
                win.grab().save(p)
                files.append(p)
            win.close()
            return files

        check("screenshots", screenshots)

    txt = json.dumps(report, indent=2, ensure_ascii=False, default=str)
    with open("kolibri-selftest.txt", "w", encoding="utf-8") as f:
        f.write(txt)
    print(txt)
    return 0 if report["ok"] else 1


def main() -> None:
    args = sys.argv[1:]
    if "--selftest" in args:
        shots = args[args.index("--shots") + 1] if "--shots" in args else None
        code = selftest("--write" in args, shots)
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)
    app = make_app()
    win = build_window()
    win.show()
    _dark_titlebar(win)
    sys.exit(app.exec())
