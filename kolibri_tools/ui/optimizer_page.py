"""Seite „Optimierer“: Tweaks mit Undo, Autostart-Manager, Bloatware-Entferner."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from .. import bloat, startup
from ..optimizer import TWEAKS, BackupStore, Tweak, TweakError
from ..winutil import IS_WIN, is_admin
from .widgets import (Banner, Card, Toggle, add_to_list, badge, clear_list, label, page_header, run_bg,
                      scroll_list)


def _btn(text: str, obj: str = "ghost") -> QPushButton:
    b = QPushButton(text)
    b.setObjectName(obj)
    b.setCursor(Qt.PointingHandCursor)
    return b


class TweakRow(Card):
    def __init__(self, tweak: Tweak, can_admin: bool):
        super().__init__()
        self.tweak = tweak
        h = QHBoxLayout(self)
        h.setContentsMargins(18, 14, 18, 14)
        h.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label(tweak.title, "rowtitle"))
        if tweak.recommended:
            top.addWidget(badge("Empfohlen", accent=True))
        if tweak.restart:
            top.addWidget(badge(tweak.restart))
        if tweak.admin:
            top.addWidget(badge("Admin"))
        self.saved = badge("Backup gespeichert")
        self.saved.hide()
        top.addWidget(self.saved)
        top.addStretch(1)
        left.addLayout(top)
        left.addWidget(label(tweak.desc, "muted", wrap=True))
        h.addLayout(left, 1)
        self.toggle = Toggle()
        if tweak.admin and not can_admin:
            self.toggle.setEnabled(False)
            self.toggle.setToolTip("Kolibri Tools als Administrator starten")
        if not IS_WIN:
            self.toggle.setEnabled(False)
        h.addWidget(self.toggle, 0, Qt.AlignVCenter)


class StartupRow(Card):
    def __init__(self, entry: startup.StartupEntry, can_admin: bool):
        super().__init__()
        self.entry = entry
        h = QHBoxLayout(self)
        h.setContentsMargins(18, 12, 18, 12)
        h.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(3)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label(entry.name, "rowtitle"))
        top.addWidget(badge(entry.source))
        top.addStretch(1)
        left.addLayout(top)
        cmd = QLabel()
        cmd.setObjectName("small")
        cmd.setToolTip(entry.command)
        self._cmd, self._cmd_text = cmd, entry.command
        left.addWidget(cmd)
        h.addLayout(left, 1)
        self.toggle = Toggle()
        self.toggle.set_silent(entry.enabled)
        if entry.admin and not can_admin:
            self.toggle.setEnabled(False)
            self.toggle.setToolTip("Kolibri Tools als Administrator starten")
        h.addWidget(self.toggle, 0, Qt.AlignVCenter)

    def resizeEvent(self, e) -> None:
        fm = QFontMetrics(self._cmd.font())
        self._cmd.setText(fm.elidedText(self._cmd_text, Qt.ElideMiddle, max(self._cmd.width() - 8, 60)))
        super().resizeEvent(e)


class OptimizerPage(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        self.admin = is_admin()
        self.store = BackupStore()
        self.busy = False

        v = QVBoxLayout(self)
        v.setContentsMargins(30, 26, 30, 26)
        v.setSpacing(16)
        v.addLayout(page_header(
            "Optimierer",
            "Jede Änderung wird vorher gesichert und lässt sich mit einem Klick rückgängig machen. "
            "Defender, Updates, Firewall und Secure Boot bleiben unberührt."))

        seg = QFrame()
        seg.setObjectName("segbar")
        sh = QHBoxLayout(seg)
        sh.setContentsMargins(4, 4, 4, 4)
        sh.setSpacing(4)
        self.group = QButtonGroup(self)
        self.stack = QStackedWidget()
        for i, name in enumerate(("Tweaks", "Autostart", "Bloatware")):
            b = QPushButton(name)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.group.addButton(b, i)
            sh.addWidget(b)
        self.group.button(0).setChecked(True)
        self.group.idClicked.connect(self._switch)
        top = QHBoxLayout()
        top.addWidget(seg)
        top.addStretch(1)
        v.addLayout(top)

        self.banner = Banner()
        v.addWidget(self.banner)
        v.addWidget(self.stack, 1)

        self._build_tweaks()
        self._build_startup()
        self._build_bloat()
        self._loaded = {0: False, 1: False, 2: False}

    # --- Navigation ---------------------------------------------------------------
    def _switch(self, i: int) -> None:
        self.stack.setCurrentIndex(i)
        self.banner.hide()
        self._ensure_loaded(i)

    def _ensure_loaded(self, i: int) -> None:
        if self._loaded.get(i):
            return
        self._loaded[i] = True
        {0: self.refresh_tweaks, 1: self.refresh_startup, 2: self.scan_bloat}[i]()

    def showEvent(self, e) -> None:
        self._ensure_loaded(self.stack.currentIndex())
        super().showEvent(e)

    def _set_busy(self, on: bool) -> None:
        self.busy = on
        for w in self.findChildren(Toggle):
            if on:
                w.setProperty("_was", w.isEnabled())
                w.setEnabled(False)
            else:
                was = w.property("_was")
                w.setEnabled(True if was is None else bool(was))
        for b in (self.btn_rec, self.btn_undo, self.btn_su, self.btn_scan, self.btn_rm):
            b.setEnabled(not on)
        if not on:
            self._update_rm()

    # --- Tweaks -------------------------------------------------------------------
    def _build_tweaks(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        self.btn_rec = _btn("Empfohlene aktivieren", "primary")
        self.btn_undo = _btn("Alles rückgängig")
        self.btn_rec.clicked.connect(self.apply_recommended)
        self.btn_undo.clicked.connect(self.undo_all)
        h = QHBoxLayout()
        h.addWidget(self.btn_rec)
        h.addWidget(self.btn_undo)
        h.addStretch(1)
        if not self.admin:
            h.addWidget(label("Ohne Adminrechte sind manche Tweaks gesperrt.", "small"))
        v.addLayout(h)
        area, self.tweak_lay = scroll_list()
        self.tweak_rows: dict[str, TweakRow] = {}
        for t in TWEAKS:
            row = TweakRow(t, self.admin)
            row.toggle.clicked.connect(lambda on, tw=t: self.toggle_tweak(tw, on))
            self.tweak_rows[t.id] = row
            add_to_list(self.tweak_lay, row)
        tip = Card()
        tl = QVBoxLayout(tip)
        tl.setContentsMargins(18, 14, 18, 14)
        tl.setSpacing(4)
        tl.addWidget(label("Noch mehr FPS, ohne Risiko", "rowtitle"))
        tl.addWidget(label(
            "Valorant: Nvidia Reflex auf „Ein + Boost“ stellen und im Vollbild spielen. "
            "Grafiktreiber über die Nvidia App aktuell halten. Monitor in Windows auf die volle "
            "Hz-Zahl stellen (Einstellungen → Anzeige → Erweitert).", "muted", wrap=True))
        add_to_list(self.tweak_lay, tip)
        v.addWidget(area, 1)
        self.stack.addWidget(w)

    def refresh_tweaks(self) -> None:
        def job():
            out = {}
            for t in TWEAKS:
                try:
                    out[t.id] = t.is_applied(self.store)
                except Exception:  # noqa: BLE001
                    out[t.id] = False
            return out

        run_bg(job, self._on_tweak_status)

    def _on_tweak_status(self, res, err) -> None:
        if err or not res:
            return
        for tid, row in self.tweak_rows.items():
            row.toggle.set_silent(bool(res.get(tid)))
            row.saved.setVisible(self.store.has(tid))

    def toggle_tweak(self, t: Tweak, on: bool) -> None:
        if self.busy:
            return
        self._set_busy(True)

        def job():
            if on:
                t.apply(self.store)
                msg = f"„{t.title}“ ist aktiv."
                if t.restart:
                    msg += f" Wirkt vollständig nach: {t.restart}."
                return msg, "ok"
            if t.revert(self.store):
                return f"„{t.title}“ wurde auf deinen alten Zustand zurückgesetzt.", "ok"
            return (f"„{t.title}“ war schon vor Kolibri Tools so eingestellt, deshalb gibt es kein Backup. "
                    "Ändern kannst du es in den Windows-Einstellungen.", "info")

        run_bg(job, self._after_tweak)

    def _after_tweak(self, res, err) -> None:
        self._set_busy(False)
        if err:
            msg = str(err) if isinstance(err, TweakError) else f"Fehler: {err}"
            self.banner.show_msg(msg, "warn")
        else:
            self.banner.show_msg(*res)
        self.refresh_tweaks()

    def apply_recommended(self) -> None:
        if self.busy:
            return
        self._set_busy(True)

        def job():
            done, fails, restart = 0, [], set()
            for t in TWEAKS:
                if not t.recommended or (t.admin and not self.admin):
                    continue
                try:
                    if t.is_applied(self.store):
                        continue
                    t.apply(self.store)
                    done += 1
                    if t.restart:
                        restart.add(t.restart)
                except Exception as e:  # noqa: BLE001
                    fails.append(f"{t.title}: {e}")
            return done, fails, restart

        def cb(res, err):
            self._set_busy(False)
            if err:
                self.banner.show_msg(f"Fehler: {err}", "warn")
            else:
                done, fails, restart = res
                if fails:
                    self.banner.show_msg(f"{done} aktiviert, {len(fails)} fehlgeschlagen:\n" + "\n".join(fails), "warn")
                elif done == 0:
                    self.banner.show_msg("Alle empfohlenen Tweaks sind schon aktiv.", "info")
                else:
                    extra = f" Für alles: {' / '.join(sorted(restart))}." if restart else ""
                    self.banner.show_msg(f"{done} Tweaks aktiviert, Backup ist gespeichert.{extra}", "ok")
            self.refresh_tweaks()

        run_bg(job, cb)

    def undo_all(self) -> None:
        if self.busy:
            return
        self._set_busy(True)

        def job():
            n, fails = 0, []
            for t in TWEAKS:
                if not self.store.has(t.id):
                    continue
                try:
                    if t.revert(self.store):
                        n += 1
                except Exception as e:  # noqa: BLE001
                    fails.append(f"{t.title}: {e}")
            return n, fails

        def cb(res, err):
            self._set_busy(False)
            if err:
                self.banner.show_msg(f"Fehler: {err}", "warn")
            else:
                n, fails = res
                if fails:
                    self.banner.show_msg("Nicht alles ging zurück:\n" + "\n".join(fails), "warn")
                elif n == 0:
                    self.banner.show_msg("Es gibt nichts rückgängig zu machen.", "info")
                else:
                    self.banner.show_msg(f"{n} Änderungen rückgängig gemacht. Dein PC ist wieder im Originalzustand.", "ok")
            self.refresh_tweaks()

        run_bg(job, cb)

    # --- Autostart ----------------------------------------------------------------
    def _build_startup(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        self.btn_su = _btn("Aktualisieren")
        self.btn_su.clicked.connect(self.refresh_startup)
        self.su_info = label("", "small")
        h = QHBoxLayout()
        h.addWidget(self.btn_su)
        h.addSpacing(8)
        h.addWidget(self.su_info)
        h.addStretch(1)
        v.addLayout(h)
        v.addWidget(label("Ausschalten löscht nichts, es funktioniert genau wie im Task-Manager. "
                          "Programme, die du beim Start brauchst (z. B. Maus- oder Audio-Software), lass an.",
                          "muted", wrap=True))
        area, self.su_lay = scroll_list()
        v.addWidget(area, 1)
        self.stack.addWidget(w)

    def refresh_startup(self) -> None:
        self.su_info.setText("Lädt …")
        run_bg(startup.list_entries, self._on_startup)

    def _on_startup(self, entries, err) -> None:
        clear_list(self.su_lay)
        if err:
            self.su_info.setText(f"Fehler: {err}")
            return
        on = sum(1 for e in entries or [] if e.enabled)
        self.su_info.setText(f"{len(entries or [])} Einträge, {on} davon starten mit Windows")
        if not entries:
            add_to_list(self.su_lay, label("Keine Autostart-Einträge gefunden.", "muted"))
        for e in entries or []:
            row = StartupRow(e, self.admin)
            row.toggle.clicked.connect(lambda checked, en=e: self.toggle_startup(en, checked))
            add_to_list(self.su_lay, row)

    def toggle_startup(self, entry: startup.StartupEntry, on: bool) -> None:
        def cb(_r, err):
            if err:
                self.banner.show_msg(f"„{entry.name}“ konnte nicht geändert werden: {err}", "warn")
                self.refresh_startup()
            else:
                self.banner.show_msg(f"„{entry.name}“ startet {'wieder' if on else 'nicht mehr'} mit Windows.", "ok")

        run_bg(lambda: startup.set_enabled(entry, on), cb)

    # --- Bloatware ----------------------------------------------------------------
    def _build_bloat(self) -> None:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        self.btn_scan = _btn("Neu scannen")
        self.btn_rm = _btn("Ausgewählte entfernen", "primary")
        self.btn_scan.clicked.connect(self.scan_bloat)
        self.btn_rm.clicked.connect(self.remove_bloat)
        self.bl_info = label("", "small")
        h = QHBoxLayout()
        h.addWidget(self.btn_rm)
        h.addWidget(self.btn_scan)
        h.addSpacing(8)
        h.addWidget(self.bl_info)
        h.addStretch(1)
        v.addLayout(h)
        v.addWidget(label("Nur vorinstallierte Werbe- und Zusatz-Apps. Store, Xbox-Apps, Fotos, Rechner und "
                          "alles Sicherheitsrelevante bleiben. Entfernte Apps kannst du jederzeit wieder aus dem "
                          "Microsoft Store installieren.", "muted", wrap=True))
        area, self.bl_lay = scroll_list()
        v.addWidget(area, 1)
        self.bl_checks: list[tuple[QCheckBox, str]] = []
        self.stack.addWidget(w)
        self._update_rm()

    def _update_rm(self) -> None:
        n = sum(1 for c, _ in getattr(self, "bl_checks", []) if c.isChecked())
        self.btn_rm.setEnabled(n > 0 and not self.busy)
        self.btn_rm.setText(f"{n} entfernen" if n else "Ausgewählte entfernen")

    def scan_bloat(self) -> None:
        self.bl_info.setText("Scanne installierte Apps …")
        run_bg(bloat.scan, self._on_bloat)

    def _on_bloat(self, items, err) -> None:
        clear_list(self.bl_lay)
        self.bl_checks = []
        if err:
            self.bl_info.setText(f"Fehler beim Scannen: {err}")
            return
        items = items or []
        self.bl_info.setText(f"{len(items)} unnötige Apps gefunden" if items else "")
        if not items:
            add_to_list(self.bl_lay, label("Sauber! Keine bekannten Werbe-Apps gefunden.", "muted"))
        for pkg, nice in items:
            card = Card()
            h = QHBoxLayout(card)
            h.setContentsMargins(18, 12, 18, 12)
            cb = QCheckBox()
            cb.setChecked(True)
            cb.toggled.connect(lambda _c: self._update_rm())
            col = QVBoxLayout()
            col.setSpacing(1)
            col.addWidget(label(nice, "rowtitle"))
            col.addWidget(label(pkg, "small"))
            h.addWidget(cb)
            h.addSpacing(4)
            h.addLayout(col, 1)
            add_to_list(self.bl_lay, card)
            self.bl_checks.append((cb, pkg))
        self._update_rm()

    def remove_bloat(self) -> None:
        pkgs = [p for c, p in self.bl_checks if c.isChecked()]
        if not pkgs or self.busy:
            return
        names = "\n".join("• " + bloat.BLOAT[p] for p in pkgs)
        if QMessageBox.question(self, "Apps entfernen?",
                                f"Diese Apps werden entfernt:\n\n{names}\n\n"
                                "Über den Microsoft Store kannst du sie jederzeit wieder installieren.") \
                != QMessageBox.Yes:
            return
        self._set_busy(True)
        self.bl_info.setText("Entferne Apps …")

        def job():
            ok, fails = 0, []
            for p in pkgs:
                good, err = bloat.remove(p)
                if good:
                    ok += 1
                else:
                    fails.append(bloat.BLOAT[p])
            return ok, fails

        def cb(res, err):
            self._set_busy(False)
            if err:
                self.banner.show_msg(f"Fehler: {err}", "warn")
            else:
                ok, fails = res
                if fails:
                    self.banner.show_msg(f"{ok} entfernt. Nicht geklappt: {', '.join(fails)}", "warn")
                else:
                    self.banner.show_msg(f"{ok} Apps entfernt.", "ok")
            self.scan_bloat()

        run_bg(job, cb)
