"""Per-GPU summary via NVML.

Wraps nvidia-ml-py. Returns one snapshot per GPU (util, VRAM, temp, power).
NVML is the right source for *aggregate* per-GPU stats; per-process attribution
on Windows WDDM is not available here and lives in process_reader instead.
"""

from __future__ import annotations

from dataclasses import dataclass

try:
    import pynvml
    _HAVE_PYNVML = True
except ImportError:  # pragma: no cover - import guard
    pynvml = None
    _HAVE_PYNVML = False


@dataclass
class GpuSummary:
    index: int
    name: str
    util_pct: int
    mem_used: int  # bytes
    mem_total: int  # bytes
    temp_c: int
    power_w: float


class GpuReader:
    """Holds the NVML session. Call init() before read(), shutdown() at exit."""

    def __init__(self) -> None:
        self.available = False
        self.error = ""
        self._handles: list = []

    def init(self) -> bool:
        if not _HAVE_PYNVML:
            self.error = "nvidia-ml-py not installed"
            return False
        try:
            pynvml.nvmlInit()
            count = pynvml.nvmlDeviceGetCount()
            self._handles = [pynvml.nvmlDeviceGetHandleByIndex(i) for i in range(count)]
            self.available = True
            self.error = ""
            return True
        except Exception as exc:  # pragma: no cover - hardware/driver dependent
            self.available = False
            self.error = str(exc)
            return False

    def names(self) -> list[str]:
        """GPU names by index (used to build the LUID->index map)."""
        out: list[str] = []
        for h in self._handles:
            try:
                name = pynvml.nvmlDeviceGetName(h)
                if isinstance(name, bytes):  # older bindings returned bytes
                    name = name.decode("utf-8", "replace")
                out.append(name)
            except Exception:  # pragma: no cover
                out.append("Unknown GPU")
        return out

    def read(self) -> list[GpuSummary]:
        if not self.available:
            return []
        out: list[GpuSummary] = []
        for i, h in enumerate(self._handles):
            try:
                name = pynvml.nvmlDeviceGetName(h)
                if isinstance(name, bytes):
                    name = name.decode("utf-8", "replace")
                util = pynvml.nvmlDeviceGetUtilizationRates(h)
                mem = pynvml.nvmlDeviceGetMemoryInfo(h)
                temp = pynvml.nvmlDeviceGetTemperature(h, pynvml.NVML_TEMPERATURE_GPU)
                try:
                    power = pynvml.nvmlDeviceGetPowerUsage(h) / 1000.0
                except Exception:
                    power = 0.0
                out.append(
                    GpuSummary(
                        index=i,
                        name=name,
                        util_pct=int(util.gpu),
                        mem_used=int(mem.used),
                        mem_total=int(mem.total),
                        temp_c=int(temp),
                        power_w=round(power, 1),
                    )
                )
            except Exception:  # pragma: no cover - per-device read failure
                continue
        return out

    def shutdown(self) -> None:
        if self.available and _HAVE_PYNVML:
            try:
                pynvml.nvmlShutdown()
            except Exception:  # pragma: no cover
                pass
        self.available = False
