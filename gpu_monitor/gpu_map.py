"""Map a Windows GPU performance-counter LUID to an NVML GPU index.

The per-process GPU counters identify their adapter by LUID (low part). NVML
identifies GPUs by index/name. The bridge is the DirectX registry, where each
adapter record carries both a human Description and its AdapterLuid (a DWORD
equal to the LUID low part). Matching the Description to the NVML device name
yields `luid_low -> gpu_index`.
"""

from __future__ import annotations

from typing import Callable, Iterable


def read_directx_adapters() -> list[tuple[str, int]]:
    """Return (description, luid_low) for every DirectX adapter in the registry.

    Windows-only; returns [] off-Windows or on any registry error.
    """
    try:
        import winreg
    except ImportError:  # pragma: no cover - non-Windows
        return []

    out: list[tuple[str, int]] = []
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\DirectX")
    except OSError:  # pragma: no cover
        return []
    try:
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            try:
                with winreg.OpenKey(root, sub) as k:
                    desc, _ = winreg.QueryValueEx(k, "Description")
                    luid, _ = winreg.QueryValueEx(k, "AdapterLuid")
                    out.append((str(desc), int(luid) & 0xFFFFFFFF))
            except OSError:
                continue
    finally:
        winreg.CloseKey(root)
    return out


def build_luid_map(
    gpu_names: Iterable[str],
    adapters: list[tuple[str, int]] | None = None,
    reader: Callable[[], list[tuple[str, int]]] = read_directx_adapters,
) -> dict[int, int]:
    """Build {luid_low: gpu_index}.

    `gpu_names` is the NVML name list (index = position). `adapters` may be
    injected for testing; otherwise it is read from the registry via `reader`.
    A registry Description matches an NVML name if either contains the other
    (case-insensitive), which tolerates minor "NVIDIA " prefix differences.
    """
    if adapters is None:
        adapters = reader()

    names = [n.strip().lower() for n in gpu_names]
    result: dict[int, int] = {}
    for desc, luid_low in adapters:
        d = desc.strip().lower()
        for idx, name in enumerate(names):
            if name and (name in d or d in name):
                result[luid_low] = idx
                break
    return result
