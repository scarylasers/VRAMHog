"""Entry point. Loads config, shows the widget, persists window position.

`python -m vramhog.main --once` prints a single merged snapshot to stdout
(no GUI) -- used for self-testing the data pipeline.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from . import APP_NAME, __version__

GB = 1024 ** 3

DEFAULTS = {
    "x": 80,
    "y": 80,
    "interval_ms": 2000,
    "compact": False,
    "tray_percent": True,
    "splash": True,
}

# Per-user local-socket name used to enforce a single running instance.
SINGLETON_NAME = "vramhog-singleton-v1"

# Pre-1.0 name; settings are carried over on first run so an in-place upgrade
# keeps the user's window position.
LEGACY_CONFIG_DIR = "gpu-monitor"


def config_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / APP_NAME / "config.json"


def _legacy_config_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / LEGACY_CONFIG_DIR / "config.json"


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    path = config_path()
    if not path.exists() and _legacy_config_path().exists():
        path = _legacy_config_path()
    try:
        cfg.update(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg: dict) -> None:
    try:
        p = config_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except OSError:
        pass


def run_once() -> int:
    """Print one snapshot of the full pipeline; returns process exit code."""
    from .gpu_reader import GpuReader
    from .gpu_map import build_luid_map
    from .process_reader import ProcessReader
    from .process_labeler import ProcessLabeler

    reader = GpuReader()
    if not reader.init():
        print(f"No NVIDIA GPU data available: {reader.error}")
        print("This tool needs an NVIDIA GPU with the official driver installed.")
        return 1
    luid_map = build_luid_map(reader.names())
    pairs = ", ".join(f"0x{k:x}:{v}" for k, v in luid_map.items())
    print(f"LUID->GPU map: {{ {pairs} }}")
    proc_reader = ProcessReader(luid_map)
    labeler = ProcessLabeler()

    gpus = reader.read()
    proc_reader.read()  # prime timer-based util counters
    time.sleep(0.7)     # let utilization accumulate a delta
    by_gpu = proc_reader.read(min_bytes=20 * 1024 * 1024)
    for g in gpus:
        print(
            f"\nGPU {g.index}  {g.name}  {g.temp_c}C {g.power_w:.0f}W  "
            f"util {g.util_pct}%  VRAM {g.mem_used/GB:.1f}/{g.mem_total/GB:.1f} GB"
        )
        for pv in by_gpu.get(g.index, [])[:5]:
            print(
                f"    - {labeler.label(pv.pid):<24} {pv.mem_bytes/GB:5.2f} GB  "
                f"{pv.util_pct:>3}%"
            )
    if -1 in by_gpu:
        print("\nUnmapped GPU:")
        for pv in by_gpu[-1][:5]:
            print(f"    - {labeler.label(pv.pid):<24} {pv.mem_bytes/GB:5.2f} GB")
    proc_reader.close()
    reader.shutdown()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog=APP_NAME.lower(),
        description=f"{APP_NAME} - always-on-top GPU and per-process VRAM widget",
    )
    parser.add_argument("--once", action="store_true", help="print one snapshot and exit")
    parser.add_argument(
        "--version", action="version", version=f"{APP_NAME} {__version__}"
    )
    args = parser.parse_args()

    if args.once:
        return run_once()

    from PySide6.QtWidgets import QApplication
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from .widget import MonitorWidget, app_icon

    cfg = load_config()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(False)  # closing the window -> tray, not exit

    # Single instance: if one is already running, tell it to show itself and exit.
    probe = QLocalSocket()
    probe.connectToServer(SINGLETON_NAME)
    if probe.waitForConnected(250):
        probe.write(b"show")
        probe.flush()
        probe.waitForBytesWritten(300)
        probe.disconnectFromServer()
        return 0
    probe.abort()

    QLocalServer.removeServer(SINGLETON_NAME)  # clear any stale socket from a crash
    server = QLocalServer()
    server.listen(SINGLETON_NAME)

    def on_move(x: int, y: int) -> None:
        cfg["x"], cfg["y"] = x, y
        save_config(cfg)

    def on_compact(compact: bool) -> None:
        cfg["compact"] = compact
        save_config(cfg)

    def on_tray_percent(enabled: bool) -> None:
        cfg["tray_percent"] = enabled
        save_config(cfg)

    def on_splash(enabled: bool) -> None:
        cfg["splash"] = enabled
        save_config(cfg)

    # Splash first, so something is on screen while NVML and the PDH counters
    # initialise -- that wait is most noticeable in the frozen build, which has
    # to unpack itself before any of this runs.
    splash = None
    if bool(cfg.get("splash", True)):
        from .splash import Splash

        splash = Splash()
        splash.start()

    w = MonitorWidget(
        interval_ms=int(cfg["interval_ms"]),
        on_move=on_move,
        compact=bool(cfg.get("compact", False)),
        on_compact=on_compact,
        tray_percent=bool(cfg.get("tray_percent", True)),
        on_tray_percent=on_tray_percent,
        splash=bool(cfg.get("splash", True)),
        on_splash=on_splash,
    )
    w.move(int(cfg["x"]), int(cfg["y"]))
    if splash is not None:
        splash.finish(w.show)  # reveal the widget as the splash goes away
    else:
        w.show()

    def on_second_launch() -> None:
        conn = server.nextPendingConnection()
        if conn is not None:
            conn.disconnectFromServer()
        w.restore()

    server.newConnection.connect(on_second_launch)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
