"""Live-Messwerte: CPU, RAM, Netzwerk, Nvidia-GPU (NVML) und die größten Prozesse."""

from __future__ import annotations

import os
import platform
import time

import psutil

from .winutil import IS_WIN, reg_get


def cpu_name() -> str:
    if IS_WIN:
        ok, _t, v = reg_get("HKLM", r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")
        if ok and v:
            return " ".join(str(v).split())
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "Prozessor"


class Sampler:
    def __init__(self) -> None:
        self.cpu_name = cpu_name()
        self.threads = psutil.cpu_count(logical=True) or 1
        self.cores = psutil.cpu_count(logical=False) or self.threads
        psutil.cpu_percent(None)
        self._net = psutil.net_io_counters()
        self._t = time.monotonic()
        self._procs: dict[int, psutil.Process] = {}
        self._own = os.getpid()
        self._nv = None
        self._gpu = None
        self.gpu_name = None
        try:
            import pynvml

            pynvml.nvmlInit()
            self._gpu = pynvml.nvmlDeviceGetHandleByIndex(0)
            self._nv = pynvml
            n = pynvml.nvmlDeviceGetName(self._gpu)
            self.gpu_name = n.decode() if isinstance(n, bytes) else str(n)
        except Exception:
            self._nv = None
            self._gpu = None

    def _gpu_sample(self):
        if not self._nv:
            return None
        nv, h = self._nv, self._gpu

        def t(fn, *a):
            try:
                return fn(*a)
            except Exception:
                return None

        u = t(nv.nvmlDeviceGetUtilizationRates, h)
        m = t(nv.nvmlDeviceGetMemoryInfo, h)
        p = t(nv.nvmlDeviceGetPowerUsage, h)
        return {
            "name": self.gpu_name,
            "util": u.gpu if u else None,
            "vram_used": m.used if m else None,
            "vram_total": m.total if m else None,
            "temp": t(nv.nvmlDeviceGetTemperature, h, nv.NVML_TEMPERATURE_GPU),
            "power": p / 1000 if p else None,
            "clock": t(nv.nvmlDeviceGetClockInfo, h, nv.NVML_CLOCK_GRAPHICS),
            "fan": t(nv.nvmlDeviceGetFanSpeed, h),
        }

    def _proc_sample(self):
        agg: dict[str, list] = {}
        seen = set()
        for p in psutil.process_iter(["name", "memory_info"]):
            pid = p.pid
            if pid in (0, self._own):
                continue
            try:
                proc = self._procs.get(pid)
                if proc is None:
                    self._procs[pid] = proc = p
                cpu = proc.cpu_percent(None)
                name = p.info.get("name") or "?"
                mi = p.info.get("memory_info")
                mem = mi.rss if mi else 0
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
            seen.add(pid)
            if name.lower() in ("system idle process", "idle"):
                continue
            a = agg.setdefault(name, [0.0, 0, 0])
            a[0] += cpu
            a[1] += mem
            a[2] += 1
        for pid in list(self._procs):
            if pid not in seen:
                del self._procs[pid]
        items = [(n, v[0] / self.threads, v[1], v[2]) for n, v in agg.items()]
        top_cpu = sorted(items, key=lambda x: x[1], reverse=True)[:7]
        top_ram = sorted(items, key=lambda x: x[2], reverse=True)[:7]
        return {"cpu": top_cpu, "ram": top_ram}

    def sample(self, procs: bool = True) -> dict:
        s: dict = {"cpu": psutil.cpu_percent(None)}
        vm = psutil.virtual_memory()
        s["ram_pct"] = vm.percent
        s["ram_total"] = vm.total
        s["ram_used"] = vm.total - vm.available
        now = time.monotonic()
        n = psutil.net_io_counters()
        dt = max(now - self._t, 1e-3)
        s["net_down"] = max(n.bytes_recv - self._net.bytes_recv, 0) / dt
        s["net_up"] = max(n.bytes_sent - self._net.bytes_sent, 0) / dt
        self._net, self._t = n, now
        s["gpu"] = self._gpu_sample()
        if procs:
            s["procs"] = self._proc_sample()
        return s
