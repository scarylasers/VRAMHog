"""Per-process VRAM + utilization via Windows GPU performance counters.

`\\GPU Process Memory(*)\\Dedicated Usage`   -> per-PID dedicated VRAM (gauge)
`\\GPU Engine(*)\\Utilization Percentage`    -> per-PID, per-engine GPU util (timer)

Both report data NVML/nvidia-smi cannot provide on WDDM — the same data Task
Manager shows. Each instance is named `pid_<PID>_luid_0x<HIGH>_0x<LOW>_phys_<N>`
(engine instances add `_eng_<E>_engtype_<TYPE>`); the LUID low part maps to a GPU
index via gpu_map.

The utilization counter is timer-based and needs two samples, so the PDH query is
held open across ticks: each refresh collects once and reports the delta since the
previous collect. A single wildcard counter per metric (read with
GetFormattedCounterArray) handles processes coming and going automatically.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

try:
    import win32pdh
    _HAVE_PDH = True
except ImportError:  # pragma: no cover - non-Windows / no pywin32
    win32pdh = None
    _HAVE_PDH = False

_INSTANCE_RE = re.compile(
    r"pid_(\d+)_luid_0x[0-9a-fA-F]+_0x([0-9a-fA-F]+)", re.IGNORECASE
)

MEM_PATH = r"\GPU Process Memory(*)\Dedicated Usage"
ENGINE_PATH = r"\GPU Engine(*)\Utilization Percentage"


@dataclass
class ProcInfo:
    pid: int
    mem_bytes: int
    util_pct: int


def parse_instance(name: str) -> tuple[int, int] | None:
    """Parse a counter instance name -> (pid, luid_low) or None if no match.

    Works for both memory and engine instances (ignores any trailing suffix).
    """
    m = _INSTANCE_RE.search(name)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2), 16)


class ProcessReader:
    """Reads per-process VRAM + GPU util, grouped by GPU index."""

    def __init__(self, luid_to_index: dict[int, int]) -> None:
        self.luid_to_index = luid_to_index
        self.unmatched_luids: set[int] = set()
        self.available = False
        self._query = None
        self._c_mem = None
        self._c_eng = None
        if _HAVE_PDH:
            try:
                self._query = win32pdh.OpenQuery()
                self._c_mem = win32pdh.AddCounter(self._query, MEM_PATH)
                self._c_eng = win32pdh.AddCounter(self._query, ENGINE_PATH)
                win32pdh.CollectQueryData(self._query)  # prime first sample
                self.available = True
            except Exception:  # pragma: no cover - PDH unavailable
                self._cleanup()

    def read(self, min_bytes: int = 0) -> dict[int, list[ProcInfo]]:
        """Return {gpu_index: [ProcInfo, ...]} sorted by VRAM descending.

        LUIDs with no known GPU index are grouped under key -1 ("Other").
        """
        if not self.available:
            return {}
        try:
            return self._read(min_bytes)
        except Exception:  # pragma: no cover - PDH transient failure
            return {}

    def _array(self, counter, fmt) -> dict[str, float]:
        try:
            return win32pdh.GetFormattedCounterArray(counter, fmt)
        except Exception:
            return {}

    def _read(self, min_bytes: int) -> dict[int, list[ProcInfo]]:
        win32pdh.CollectQueryData(self._query)
        mem = self._array(self._c_mem, win32pdh.PDH_FMT_LARGE)
        eng = self._array(self._c_eng, win32pdh.PDH_FMT_DOUBLE)

        # (gpu_index, pid) -> [mem_bytes, util_sum]
        merged: dict[tuple[int, int], list[float]] = {}

        for inst, val in mem.items():
            parsed = parse_instance(inst)
            if not parsed or not val:
                continue
            pid, luid_low = parsed
            idx = self._index_for(luid_low)
            merged.setdefault((idx, pid), [0.0, 0.0])[0] += float(val)

        for inst, val in eng.items():
            parsed = parse_instance(inst)
            if not parsed or not val:
                continue
            pid, luid_low = parsed
            idx = self._index_for(luid_low)
            merged.setdefault((idx, pid), [0.0, 0.0])[1] += float(val)

        grouped: dict[int, list[ProcInfo]] = {}
        for (idx, pid), (mem_bytes, util) in merged.items():
            if mem_bytes < min_bytes and util < 1:
                continue
            grouped.setdefault(idx, []).append(
                ProcInfo(pid=pid, mem_bytes=int(mem_bytes), util_pct=min(100, round(util)))
            )

        for procs in grouped.values():
            procs.sort(key=lambda p: (p.mem_bytes, p.util_pct), reverse=True)
        return grouped

    def _index_for(self, luid_low: int) -> int:
        idx = self.luid_to_index.get(luid_low, -1)
        if idx == -1:
            self.unmatched_luids.add(luid_low)
        return idx

    def _cleanup(self) -> None:
        if self._query is not None and _HAVE_PDH:
            try:
                win32pdh.CloseQuery(self._query)
            except Exception:  # pragma: no cover
                pass
        self._query = None
        self.available = False

    def close(self) -> None:
        self._cleanup()
