"""Entry point. Loads config, shows the widget, persists window position.

`python -m gpu_monitor.main --once` prints a single merged snapshot to stdout
(no GUI) -- used for self-testing the data pipeline.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

GB = 1024 ** 3

DEFAULTS = {"x": 80, "y": 80, "interval_ms": 2000, "compact": False, "tray_percent": True}

# Per-user local-socket name used to enforce a single running instance.
SINGLETON_NAME = "gpu-monitor-singleton-v1"


def config_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "gpu-monitor" / "config.json"


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(config_path().read_text(encoding="utf-8")))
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
        print(f"NVML unavailable: {reader.error}")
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
    parser = argparse.ArgumentParser(description="Lightweight GPU monitor")
    parser.add_argument("--once", action="store_true", help="print one snapshot and exit")
    args = parser.parse_args()

    if args.once:
        return run_once()

    from PySide6.QtWidgets import QApplication
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from .widget import MonitorWidget

    cfg = load_config()
    app = QApplication(sys.argv)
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

    w = MonitorWidget(
        interval_ms=int(cfg["interval_ms"]),
        on_move=on_move,
        compact=bool(cfg.get("compact", False)),
        on_compact=on_compact,
        tray_percent=bool(cfg.get("tray_percent", True)),
        on_tray_percent=on_tray_percent,
    )
    w.move(int(cfg["x"]), int(cfg["y"]))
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
