# VRAMHog — Design notes

**Date:** 2026-05-30 · written before the tool was named VRAMHog

These are the original design notes, kept because the "why" is the interesting
part: the reasoning below is what stops a future contributor from "simplifying"
the per-process path back to `nvidia-smi`, which cannot work on Windows.

## Goal

A lightweight, always-on-top desktop widget for keeping an eye on the machine's two
GPUs while many processes (ComfyUI, AnimateDiff, Ollama, etc.) compete for them. Shows
live per-GPU usage **and** per-process VRAM attribution so the user can answer "what's
hogging GPU 0 right now?" at a glance. Minimizes to the system tray.

## Development hardware

Designed and validated against a two-GPU Windows box (an RTX 4080 SUPER and a
GTX 1660 Ti). Nothing about either card is special-cased — the GPU list, the
LUIDs and the counter instances are all enumerated at runtime — but a two-GPU
machine is what made the per-process attribution problem worth solving.

## Key technical findings (validated against the live system before design lock)

Per-process GPU memory **cannot** come from NVML or `nvidia-smi` on this machine —
consumer GPUs run in **WDDM** mode, where both return `N/A` for per-process memory and
enumerate every process that merely holds a GPU context. The reliable source on Windows
is the **Windows GPU performance counters** (the same source Task Manager uses):

- `\GPU Process Memory(*)\Dedicated Usage` → real per-PID dedicated VRAM (bytes).
- Instance name format: `pid_<PID>_luid_0x<HIGH>_0x<LOW>_phys_<N>`.
- The LUID low part identifies the physical GPU.

GPU → LUID mapping is deterministic via the registry: under
`HKLM\SOFTWARE\Microsoft\DirectX\*`, each adapter record has `Description` (e.g.
"NVIDIA GeForce RTX 4080 SUPER") and `AdapterLuid` (a DWORD equal to the LUID **low**
part). Matching `Description` to the NVML device name yields `LUID low → GPU index`.

Counters are read in-process via **`win32pdh`** (pywin32, already installed) — no
spawning `nvidia-smi`/`Get-Counter` per tick.

## Architecture

Five focused units. Reader units have no Qt knowledge and are unit-testable.

### 1. `vramhog/gpu_reader.py` — per-GPU summary (NVML)
- `init()` / `shutdown()` wrap `nvmlInit`/`nvmlShutdown`.
- `read() -> list[GpuSummary]` where `GpuSummary` has: `index, name, util_pct,
  mem_used, mem_total, temp_c, power_w`.
- On NVML failure returns `[]` and sets an `available=False` flag the UI can show as a
  clear "NVML unavailable" state rather than crashing.

### 2. `vramhog/gpu_map.py` — LUID low → GPU index
- `build_luid_map(gpu_names: list[str]) -> dict[int, int]` reads the DirectX registry,
  parses `AdapterLuid` (DWORD) + `Description`, and maps `luid_low → gpu_index` by
  matching `Description` to the NVML names. Stale registry entries are harmless.
- Pure logic given an injectable registry-reader, so it is unit-testable.

### 3. `vramhog/process_reader.py` — per-process VRAM (win32pdh)
- Opens a PDH query once, expands `\GPU Process Memory(*)\Dedicated Usage`.
- `read() -> dict[int, list[ProcVram]]` keyed by GPU index, each `ProcVram` =
  `{pid, mem_bytes}`. Instance-name parsing (`pid_…_luid_…`) is a pure helper
  (`parse_instance(name)`) that is unit-tested.
- A process that uses both GPUs appears under both indices.
- Re-expands the wildcard each tick so newly started processes appear; degrades to an
  empty dict on PDH error (UI then shows summary only).

### 4. `vramhog/process_labeler.py` — PID → friendly label (psutil)
- `label(pid) -> str`: read `psutil.Process(pid)` name + cmdline, match a keyword map
  (`comfyui→ComfyUI`, `animatediff→AnimateDiff`, `ollama→Ollama`, `a1111/stable-diffusion`,
  etc.). Fallback: `"<exe> (<pid>)"`. Pure matching logic (`match_label(name, cmdline)`)
  is unit-tested; the psutil lookup and a per-PID cache wrap it.
- Keyword map lives in a module-level dict that is trivial to extend.

### 5. `vramhog/widget.py` + `vramhog/main.py` — UI
- Frameless (`FramelessWindowHint`) + `WindowStaysOnTopHint`, dark, compact.
- One card per GPU: name, temp/power on the right; a util bar (% ) and a VRAM bar
  (used / total GB); below, the top ~3 processes on that GPU by VRAM with their labels.
- Bars color-shift green → amber → red as they fill.
- Custom title strip with minimize (→ tray) and close. Dragging anywhere on the body
  moves the window.
- A `QSystemTrayIcon` with Restore / Quit; clicking the tray icon restores.
- A `QTimer` at **2000 ms** drives refresh: calls the three readers, merges, repaints.
- Window position persisted to `%APPDATA%/VRAMHog/config.json` (also holds the
  refresh interval so it can be tuned without a code change).

## Data flow (per tick)

```
QTimer(2s)
  → gpu_reader.read()         # [GpuSummary] from NVML
  → process_reader.read()     # {gpu_idx: [ProcVram]} from win32pdh, via gpu_map
  → for each proc: process_labeler.label(pid)
  → widget merges + repaints cards
```

`gpu_map` is built once at startup from the NVML names and cached; rebuilt only if a
counter LUID is seen that isn't in the map (hot-plug / driver reset safety).

## Error handling

- NVML init fails → widget shows "NVML unavailable — check driver"; no crash.
- PDH query fails → per-process lists empty, summary still shown.
- `psutil.NoSuchProcess` / `AccessDenied` → fall back to raw PID label.
- A counter LUID with no GPU match → that process grouped under "Other GPU" rather than
  dropped.

## Testing

Unit tests (pytest), no GPU required — pure helpers with injected/mocked inputs:
- `parse_instance()` — well-formed, malformed, both-GPU, missing-phys cases.
- `build_luid_map()` — name matching, stale entries, unmatched names.
- `match_label()` — each keyword, cmdline-vs-name precedence, fallback.

Integration smoke test: a `--once` CLI flag on `main.py` prints one merged snapshot to
stdout (used for self-test without showing the GUI), plus a real windowed launch to
confirm rendering.

## Out of scope (YAGNI)

Alerting, multi-machine, fan/clock/PCIe detail. The config file leaves room to add a
refresh-interval tweak without code changes; everything else is deferred.

*(Sparklines were on this list and shipped anyway — a 60-sample deque turned out to be
cheaper than the rule against it.)*

## Project layout

```
vramhog/
  __init__.py
  gpu_reader.py       NVML per-GPU summary
  gpu_map.py          LUID low -> GPU index, via the DirectX registry
  process_reader.py   per-process VRAM + util, via win32pdh
  process_labeler.py  PID -> friendly name, via psutil
  widget.py           the PySide6 UI
  autostart.py        Start-with-Windows shortcut management
  main.py             config, single-instance guard, entry point
tests/                pure-logic tests; no GPU required
assets/make_icon.py   generates assets/vramhog.ico and docs/logo.png
launcher.py           PyInstaller entry shim (see its docstring)
VRAMHog.spec          one-file build definition
build_exe.ps1         icon -> tests -> build -> smoke test -> SHA-256
```
