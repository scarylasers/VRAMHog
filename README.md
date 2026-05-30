# GPU Monitor

A lightweight, always-on-top desktop widget for watching multiple GPUs and the
processes using them. Built for a multi-GPU Windows box where ComfyUI,
AnimateDiff, Ollama, etc. compete for VRAM.

![screenshot](docs/screenshot.png)

## What it shows

- **Per GPU:** utilization %, VRAM used / total, temperature, power draw.
- **Per process:** the top processes holding VRAM on *each* GPU, with friendly
  labels (ComfyUI, AnimateDiff, Ollama, …) instead of bare `python.exe`.
- Minimize to the system tray; click the tray icon to restore. Drag anywhere on
  the widget to move it — position is remembered.

## How it works (Windows specifics)

Consumer NVIDIA GPUs run in WDDM mode, where NVML and `nvidia-smi` **cannot**
report per-process VRAM. So this uses a hybrid source:

- **NVML** (`nvidia-ml-py`) for the per-GPU summary.
- **Windows GPU performance counters** (`\GPU Process Memory(*)\Dedicated Usage`,
  via `win32pdh`) for per-process VRAM — the same data Task Manager uses.
- Counters identify their GPU by **LUID**; the LUID is mapped to an NVML GPU
  index through the DirectX registry (`HKLM\SOFTWARE\Microsoft\DirectX`).

## Install

```powershell
cd C:\Projects\PycharmProjects\gpu-monitor
pip install -r requirements.txt
```

## Run

```powershell
python -m gpu_monitor.main          # the widget
python -m gpu_monitor.main --once   # print one snapshot to the console (self-test)
```

For a windowless always-on launch (e.g. from the Startup folder), use
`launch_silent.vbs`, which runs it under `pythonw.exe` with no console.

## Config

Window position and refresh interval are stored in
`%APPDATA%\gpu-monitor\config.json`:

```json
{ "x": 80, "y": 80, "interval_ms": 2000 }
```

Lower `interval_ms` for snappier updates; raise it to reduce overhead.

## Extending process labels

Edit `KEYWORD_MAP` in `gpu_monitor/process_labeler.py` — each entry is
`(substring_to_match, friendly_label)`, matched against the process name + full
command line, first match wins.

## Tests

```powershell
python -m pytest -q
```

Tests cover the pure logic (counter-instance parsing, LUID mapping, label
matching) and need no GPU.
