"""Seite „Monitor“: Live-Werte, Verlaufsgrafen und die größten Leistungsfresser."""

from __future__ import annotations

import os

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..monitor import Sampler
from ..winutil import de, fmt_bytes, fmt_rate
from .. import theme as T
from .widgets import Bar, Card, Sparkline, label, page_header


class MonitorWorker(QThread):
    sample = Signal(object)
    ready = Signal(object)

    def __init__(self):
        super().__init__()
        self._active = False
        self._stop = False

    def set_active(self, on: bool) -> None:
        self._active = on

    def stop(self) -> None:
        self._stop = True
        self.wait(3000)

    def run(self) -> None:
        sampler = Sampler()
        self.ready.emit({"cpu": sampler.cpu_name, "threads": sampler.threads, "cores": sampler.cores,
                         "gpu": sampler.gpu_name})
        tick = 0
        while not self._stop:
            if self._active:
                try:
                    self.sample.emit(sampler.sample(procs=tick % 2 == 0))
                except Exception:  # noqa: BLE001 – Messfehler nie die App abschießen lassen
                    pass
                tick += 1
            for _ in range(10):
                if self._stop:
                    return
                self.msleep(100)


class StatCard(Card):
    def __init__(self, title: str, maxv: float | None = 100):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 12)
        v.setSpacing(2)
        top = QHBoxLayout()
        top.addWidget(label(title.upper(), "cardtitle"))
        top.addStretch(1)
        self.chip = label("", "chip")
        self.chip.hide()
        top.addWidget(self.chip)
        v.addLayout(top)
        v.addSpacing(4)
        self.big = label("–", "big")
        self.sub = label("", "muted")
        self.sub.setWordWrap(True)
        self.spark = Sparkline(maxv=maxv)
        v.addWidget(self.big)
        v.addWidget(self.sub)
        v.addSpacing(6)
        v.addWidget(self.spark, 1)

    def set_chip(self, text: str | None, color: str | None = None) -> None:
        if not text:
            self.chip.hide()
            return
        self.chip.setText(text)
        self.chip.setStyleSheet(f"color: {color};" if color else "")
        self.chip.show()


class ProcList(Card):
    ROWS = 7

    def __init__(self, title: str):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(9)
        v.addWidget(label(title.upper(), "cardtitle"))
        v.addSpacing(2)
        self.rows = []
        for _ in range(self.ROWS):
            h = QHBoxLayout()
            h.setSpacing(10)
            name = QLabel("")
            name.setFixedWidth(170)
            bar = Bar(6)
            val = label("", "value")
            val.setFixedWidth(78)
            val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            h.addWidget(name)
            h.addWidget(bar, 1)
            h.addWidget(val)
            v.addLayout(h)
            self.rows.append((name, bar, val))
        v.addStretch(1)

    def set_rows(self, items: list[tuple[str, float, str]]) -> None:
        for i, (name, bar, val) in enumerate(self.rows):
            if i < len(items):
                n, frac, text = items[i]
                fm = QFontMetrics(name.font())
                name.setText(fm.elidedText(n, Qt.ElideRight, name.width() - 4))
                name.setToolTip(n)
                bar.set(frac)
                val.setText(text)
            else:
                name.setText("")
                bar.set(0)
                val.setText("")


def _pretty(name: str, count: int) -> str:
    stem = os.path.splitext(name)[0] if name.lower().endswith(".exe") else name
    return f"{stem}  ×{count}" if count > 1 else stem


class MonitorPage(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        v = QVBoxLayout(self)
        v.setContentsMargins(30, 26, 30, 26)
        v.setSpacing(18)
        v.addLayout(page_header("Live-Monitor",
                                "Aktualisiert jede Sekunde. Pausiert automatisch, wenn du den Tab wechselst, "
                                "damit das Tool selbst keine Leistung frisst."))
        grid = QGridLayout()
        grid.setSpacing(14)
        self.cpu = StatCard("CPU")
        self.gpu = StatCard("Grafikkarte")
        self.ram = StatCard("Arbeitsspeicher")
        self.net = StatCard("Netzwerk", maxv=None)
        grid.addWidget(self.cpu, 0, 0)
        grid.addWidget(self.gpu, 0, 1)
        grid.addWidget(self.ram, 1, 0)
        grid.addWidget(self.net, 1, 1)
        v.addLayout(grid, 3)
        row = QHBoxLayout()
        row.setSpacing(14)
        self.pcpu = ProcList("Größte CPU-Fresser")
        self.pram = ProcList("Größte RAM-Fresser")
        row.addWidget(self.pcpu)
        row.addWidget(self.pram)
        v.addLayout(row, 2)

        self.info = {}
        self.worker = MonitorWorker()
        self.worker.sample.connect(self.on_sample)
        self.worker.ready.connect(self.on_ready)
        self.worker.start()

    def showEvent(self, e) -> None:
        self.worker.set_active(True)
        super().showEvent(e)

    def hideEvent(self, e) -> None:
        self.worker.set_active(False)
        super().hideEvent(e)

    def shutdown(self) -> None:
        self.worker.stop()

    def on_ready(self, info: dict) -> None:
        self.info = info
        self.cpu.sub.setText(info["cpu"])
        self.cpu.set_chip(f"{info['cores']} Kerne · {info['threads']} Threads")
        if not info.get("gpu"):
            self.gpu.big.setText("–")
            self.gpu.sub.setText("Keine Nvidia-GPU erkannt. Ist der Nvidia-Treiber installiert?")

    def on_sample(self, s: dict) -> None:
        self.cpu.big.setText(f"{s['cpu']:.0f} %")
        self.cpu.spark.push(s["cpu"])

        g = s.get("gpu")
        if g:
            util = g.get("util")
            self.gpu.big.setText(f"{util} %" if util is not None else "–")
            self.gpu.spark.push(util or 0)
            parts = [g.get("name") or "Nvidia-GPU"]
            if g.get("vram_used") is not None:
                parts.append(f"VRAM {de(g['vram_used'] / 2**30)} / {de(g['vram_total'] / 2**30)} GB")
            if g.get("power"):
                parts.append(f"{g['power']:.0f} W")
            self.gpu.sub.setText(" · ".join(parts))
            t = g.get("temp")
            if t is not None:
                col = T.GOOD if t < 70 else T.WARN if t < 83 else T.BAD
                self.gpu.set_chip(f"{t} °C", col)

        self.ram.big.setText(f"{s['ram_pct']:.0f} %")
        self.ram.sub.setText(f"{de(s['ram_used'] / 2**30)} von {de(s['ram_total'] / 2**30)} GB belegt")
        self.ram.spark.push(s["ram_pct"])

        self.net.big.setText("↓ " + fmt_rate(s["net_down"]))
        self.net.sub.setText("↑ " + fmt_rate(s["net_up"]) + " Upload")
        self.net.spark.push(s["net_down"])

        procs = s.get("procs")
        if procs:
            self.pcpu.set_rows([(_pretty(n, c), cpu / 100, f"{de(cpu)} %") for n, cpu, _m, c in procs["cpu"]])
            total = s["ram_total"] or 1
            self.pram.set_rows([(_pretty(n, c), mem / total, fmt_bytes(mem)) for n, _cpu, mem, c in procs["ram"]])
