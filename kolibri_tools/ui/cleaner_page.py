"""Seite „Cleaner“: Laufwerke, Scan der Aufräumziele, Aufräumen."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QMessageBox, QPushButton, QVBoxLayout, QWidget

from .. import cleaner
from ..winutil import de, fmt_bytes
from .widgets import Banner, Bar, Card, add_to_list, label, page_header, run_bg, scroll_list


class DriveCard(Card):
    def __init__(self, mount: str, total: int, used: int, free: int):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(7)
        h = QHBoxLayout()
        h.addWidget(label(f"Laufwerk {mount.rstrip(chr(92))}", "rowtitle"))
        h.addStretch(1)
        h.addWidget(label(f"{de(used / total * 100, 0)} %", "value"))
        v.addLayout(h)
        bar = Bar(7)
        bar.set(used / total)
        v.addWidget(bar)
        v.addWidget(label(f"{fmt_bytes(free)} frei von {fmt_bytes(total)}", "small"))
        self.setMinimumWidth(200)


class TargetRow(Card):
    def __init__(self, t: cleaner.Target):
        super().__init__()
        self.t = t
        h = QHBoxLayout(self)
        h.setContentsMargins(18, 12, 18, 12)
        h.setSpacing(12)
        self.cb = QCheckBox()
        self.cb.setChecked(t.default)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(label(t.name, "rowtitle"))
        col.addWidget(label(t.desc, "muted", wrap=True))
        self.size = label("…", "value")
        self.size.setMinimumWidth(110)
        self.size.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        h.addWidget(self.cb, 0, Qt.AlignVCenter)
        h.addLayout(col, 1)
        h.addWidget(self.size, 0, Qt.AlignVCenter)
        self.bytes = 0

    def set_result(self, r: cleaner.ScanResult | None) -> None:
        if r is None:
            self.size.setText("–")
            self.bytes = 0
            return
        self.bytes = r.bytes
        self.size.setText(fmt_bytes(r.bytes) if r.files else "leer")


class CleanerPage(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        self.busy = False
        self._scanned = False
        v = QVBoxLayout(self)
        v.setContentsMargins(30, 26, 30, 26)
        v.setSpacing(16)
        v.addLayout(page_header("Cleaner",
                                "Räumt Temp-Dateien und Caches auf. Dateien, die gerade benutzt werden, "
                                "werden übersprungen. Deine eigenen Dateien bleiben unangetastet."))
        self.drive_row = QHBoxLayout()
        self.drive_row.setSpacing(12)
        v.addLayout(self.drive_row)

        h = QHBoxLayout()
        self.btn_clean = QPushButton("Aufräumen")
        self.btn_clean.setObjectName("primary")
        self.btn_scan = QPushButton("Neu scannen")
        self.btn_scan.setObjectName("ghost")
        for b in (self.btn_clean, self.btn_scan):
            b.setCursor(Qt.PointingHandCursor)
        self.btn_clean.clicked.connect(self.do_clean)
        self.btn_scan.clicked.connect(self.scan)
        self.info = label("", "small")
        h.addWidget(self.btn_clean)
        h.addWidget(self.btn_scan)
        h.addSpacing(8)
        h.addWidget(self.info)
        h.addStretch(1)
        v.addLayout(h)
        self.banner = Banner()
        v.addWidget(self.banner)

        area, lay = scroll_list()
        self.rows: list[TargetRow] = []
        for t in cleaner.TARGETS:
            r = TargetRow(t)
            r.cb.toggled.connect(lambda _c: self._update_total())
            self.rows.append(r)
            add_to_list(lay, r)
        v.addWidget(area, 1)
        self._update_total()

    def showEvent(self, e) -> None:
        if not self._scanned:
            self._scanned = True
            self.scan()
        super().showEvent(e)

    def _update_total(self) -> None:
        total = sum(r.bytes for r in self.rows if r.cb.isChecked())
        self.btn_clean.setText(f"Aufräumen ({fmt_bytes(total)})" if total else "Aufräumen")
        self.btn_clean.setEnabled(not self.busy and any(r.cb.isChecked() for r in self.rows))

    def _set_busy(self, on: bool) -> None:
        self.busy = on
        self.btn_scan.setEnabled(not on)
        for r in self.rows:
            r.cb.setEnabled(not on)
        self._update_total()

    def refresh_drives(self) -> None:
        def cb(drives, err):
            while self.drive_row.count():
                it = self.drive_row.takeAt(0)
                if it.widget():
                    it.widget().deleteLater()
            for d in (drives or [])[:4]:
                self.drive_row.addWidget(DriveCard(*d))
            self.drive_row.addStretch(1)

        run_bg(cleaner.drives, cb)

    def scan(self) -> None:
        if self.busy:
            return
        self._set_busy(True)
        self.info.setText("Scanne …")
        for r in self.rows:
            r.size.setText("…")
        self.refresh_drives()

        def job():
            out = {}
            for t in cleaner.TARGETS:
                try:
                    out[t.id] = cleaner.scan(t)
                except Exception:  # noqa: BLE001
                    out[t.id] = None
            return out

        run_bg(job, self._on_scan)

    def _on_scan(self, res, err) -> None:
        self._set_busy(False)
        res = res or {}
        for r in self.rows:
            r.set_result(res.get(r.t.id))
        total = sum(r.bytes for r in self.rows)
        self.info.setText(f"Insgesamt {fmt_bytes(total)} gefunden")
        self._update_total()

    def do_clean(self) -> None:
        sel = [r.t for r in self.rows if r.cb.isChecked()]
        if not sel or self.busy:
            return
        if any(t.kind == "recycle" for t in sel):
            if QMessageBox.question(self, "Papierkorb leeren?",
                                    "Der Papierkorb wird endgültig geleert. Weitermachen?") != QMessageBox.Yes:
                return
        self._set_busy(True)
        self.btn_clean.setEnabled(False)
        self.info.setText("Räume auf …")

        def job():
            total = cleaner.CleanResult()
            for t in sel:
                try:
                    r = cleaner.clean(t)
                except Exception:  # noqa: BLE001
                    continue
                total.freed += r.freed
                total.deleted += r.deleted
                total.skipped += r.skipped
            return total

        def cb(res, err):
            self._set_busy(False)
            if err:
                self.banner.show_msg(f"Fehler: {err}", "warn")
            else:
                msg = f"{fmt_bytes(res.freed)} freigegeben · {res.deleted} Dateien entfernt"
                if res.skipped:
                    msg += f" · {res.skipped} übersprungen (gerade in Benutzung)"
                self.banner.show_msg(msg, "ok")
            self.scan()

        run_bg(job, cb)
