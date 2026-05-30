"""Lightweight always-on-top GPU monitor for Windows.

Per-GPU summary from NVML; per-process VRAM from Windows performance counters
(the same source Task Manager uses), correlated to GPUs via the DirectX registry.
"""

__version__ = "1.0.0"
