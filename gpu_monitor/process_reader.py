"""Per-process VRAM via Windows GPU performance counters (win32pdh).

`\\GPU Process Memory(*)\\Dedicated Usage` reports per-PID dedicated VRAM — the
same data Task Manager shows — which NVML/nvidia-smi cannot provide on WDDM.
Each counter instance is named `pid_<PID>_luid_0x<HIGH>_0x<LOW>_phys_<N>`; the
LUID low part is mapped to a GPU index via gpu_map.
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


@dataclass
class ProcVram:
    pid: int
    mem_bytes: int


def parse_instance(name: str) -> tuple[int, int] | None:
    """Parse a counter instance name -> (pid, luid_low) or None if no match."""
    m = _INSTANCE_RE.search(name)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2), 16)


class ProcessReader:
    """Reads per-process dedicated VRAM and groups it by GPU index."""

    COUNTER_PATH = r"\GPU Process Memory(*)\Dedicated Usage"

    def __init__(self, luid_to_index: dict[int, int]) -> None:
        self.luid_to_index = luid_to_index
        self.available = _HAVE_PDH
        self.unmatched_luids: set[int] = set()

    def read(self, min_bytes: int = 0) -> dict[int, list[ProcVram]]:
        """Return {gpu_index: [ProcVram, ...]} sorted by VRAM descending.

        LUIDs with no known GPU index are grouped under key -1 ("Other").
        """
        if not self.available:
            return {}
        try:
            return self._read()
        except Exception:  # pragma: no cover - PDH transient failure
            return {}

    def _read(self, min_bytes: int = 0) -> dict[int, list[ProcVram]]:
        query = win32pdh.OpenQuery()
        added: list[int] = []
        try:
            try:
                paths = win32pdh.ExpandCounterPath(self.COUNTER_PATH)
            except Exception:
                paths = []
            handles: list[tuple[str, int]] = []
            for p in paths:
                try:
                    handles.append((p, win32pdh.AddCounter(query, p)))
                except Exception:
                    continue
            if not handles:
                return {}
            win32pdh.CollectQueryData(query)

            grouped: dict[int, list[ProcVram]] = {}
            for path, counter in handles:
                try:
                    _, val = win32pdh.GetFormattedCounterValue(
                        counter, win32pdh.PDH_FMT_LARGE
                    )
                except Exception:
                    continue
                if not val or val < min_bytes:
                    continue
                parsed = parse_instance(path)
                if not parsed:
                    continue
                pid, luid_low = parsed
                idx = self.luid_to_index.get(luid_low, -1)
                if idx == -1:
                    self.unmatched_luids.add(luid_low)
                grouped.setdefault(idx, []).append(ProcVram(pid=pid, mem_bytes=int(val)))

            for procs in grouped.values():
                procs.sort(key=lambda pv: pv.mem_bytes, reverse=True)
            return grouped
        finally:
            win32pdh.CloseQuery(query)
