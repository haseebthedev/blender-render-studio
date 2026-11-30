"""Live numbers about the PC: graphics card, CPU, RAM, free disk, and whether Blender is open elsewhere."""

import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path

import psutil

NVSMI = shutil.which("nvidia-smi")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
GPU_FIELDS = ["name", "utilization.gpu", "memory.used", "memory.total", "power.draw", "temperature.gpu"]


def _num(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def query_gpu() -> dict | None:
    if not NVSMI:
        return None
    try:
        out = subprocess.run([NVSMI, f"--query-gpu={','.join(GPU_FIELDS)}", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5, creationflags=NO_WINDOW).stdout
        name, util, used, total, power, temp = [v.strip() for v in out.splitlines()[0].split(",")]
    except Exception:
        return None
    return {"name": name, "util": _num(util), "mem_used_mb": _num(used), "mem_total_mb": _num(total),
            "power_w": _num(power), "temp_c": _num(temp)}


class SystemMonitor:
    """Samples once a second in a background thread; `snapshot` always holds the latest numbers."""

    def __init__(self, work_dir: Callable[[], str]):
        self._work_dir = work_dir
        self.snapshot: dict = {}
        self.own_pids: set[int] = set()  # Blender processes started by our jobs
        self._thread = threading.Thread(target=self._loop, name="system-monitor", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def _other_blenders(self) -> int:
        count = 0
        for p in psutil.process_iter(["name", "pid", "ppid"]):
            if (p.info["name"] or "").lower() == "blender.exe" and not (
                    p.info["pid"] in self.own_pids or p.info["ppid"] in self.own_pids):
                count += 1
        return count

    def _disk(self) -> dict | None:
        try:
            folder = Path(self._work_dir())
            usage = shutil.disk_usage(folder.anchor or folder)
            return {"path": str(folder), "free_gb": usage.free / 2**30, "total_gb": usage.total / 2**30}
        except OSError:
            return None

    def _loop(self) -> None:
        psutil.cpu_percent(None)
        tick, other_blenders, disk = 0, 0, None
        while True:
            try:
                if tick % 5 == 0:
                    other_blenders, disk = self._other_blenders(), self._disk()
                vm = psutil.virtual_memory()
                self.snapshot = {
                    "time": time.time(),
                    "cpu": psutil.cpu_percent(None),
                    "ram_total_gb": vm.total / 2**30,
                    "ram_free_gb": vm.available / 2**30,
                    "gpu": query_gpu(),
                    "disk": disk,
                    "other_blenders": other_blenders,
                }
            except Exception:
                pass
            tick += 1
            time.sleep(1)
