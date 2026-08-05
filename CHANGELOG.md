# Changelog

## 1.0.0 — 2026-08-05

First public release.

- Per-GPU utilization, VRAM, temperature and power draw, with a ~2 minute
  utilization sparkline.
- Per-process VRAM **and** GPU utilization, with friendly app labels, read from
  Windows GPU performance counters (NVML cannot provide this on WDDM).
- Compact view (~400×50 bar strip), toggled by double-click or from the tray.
- Live GPU% rendered as the system tray icon, colour-coded.
- **Start with Windows** toggle in the tray menu.
- Single-instance guard — a second launch restores the running widget.
- Standalone `VRAMHog.exe` build for people without Python.

Previously developed privately as `gpu-monitor`. Settings from that version are
carried over automatically on first run.
