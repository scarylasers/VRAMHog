"""Start-with-Windows support, via a shortcut in the user's Startup folder.

A Startup shortcut is used rather than an `HKCU\\...\\Run` value for one
practical reason: a shortcut carries a WorkingDirectory. Running from source
means launching `pythonw.exe -m vramhog.main`, which only resolves if the
repository root is the working directory -- a Run value cannot express that.

It is also the friendlier option for a non-technical user: the entry is a file
they can see, and Task Manager's Startup tab lists it by name.

Every function degrades to a no-op / False rather than raising, so a locked-down
machine simply shows the menu item unchecked instead of crashing the widget.
"""

from __future__ import annotations

import sys
from pathlib import Path

from . import APP_NAME

SHORTCUT_NAME = f"{APP_NAME}.lnk"


def is_frozen() -> bool:
    """True when running from a PyInstaller-built .exe."""
    return bool(getattr(sys, "frozen", False))


def launch_target() -> tuple[str, str, str]:
    """Return (target_path, arguments, working_directory) for a startup entry.

    Frozen builds point straight at the .exe. Source checkouts go through
    `pythonw.exe` (the console-less interpreter) with the repo root as the
    working directory so that `-m vramhog.main` resolves.
    """
    if is_frozen():
        exe = Path(sys.executable).resolve()
        return str(exe), "", str(exe.parent)

    interp = Path(sys.executable).resolve()
    pythonw = interp.with_name("pythonw.exe")
    if not pythonw.exists():  # pragma: no cover - unusual install layout
        pythonw = interp
    root = Path(__file__).resolve().parent.parent
    return str(pythonw), "-m vramhog.main", str(root)


def startup_dir() -> Path | None:
    """The current user's Startup folder, or None if it can't be located."""
    try:
        import os

        appdata = os.environ.get("APPDATA")
        if not appdata:
            return None
        p = (
            Path(appdata)
            / "Microsoft"
            / "Windows"
            / "Start Menu"
            / "Programs"
            / "Startup"
        )
        return p if p.is_dir() else None
    except OSError:  # pragma: no cover
        return None


def shortcut_path() -> Path | None:
    d = startup_dir()
    return (d / SHORTCUT_NAME) if d else None


def is_enabled() -> bool:
    p = shortcut_path()
    return bool(p and p.exists())


def set_enabled(enabled: bool) -> bool:
    """Create or remove the Startup shortcut. Returns the resulting state."""
    p = shortcut_path()
    if p is None:
        return False
    if not enabled:
        try:
            p.unlink(missing_ok=True)
        except OSError:  # pragma: no cover - file in use / permissions
            return is_enabled()
        return False
    return _create_shortcut(p)


def _create_shortcut(path: Path) -> bool:
    try:
        import win32com.client  # part of pywin32, already required for win32pdh
    except ImportError:  # pragma: no cover - pywin32 missing
        return False

    target, args, workdir = launch_target()
    icon = Path(__file__).resolve().parent.parent / "assets" / "vramhog.ico"
    try:
        shell = win32com.client.Dispatch("WScript.Shell")
        sc = shell.CreateShortcut(str(path))
        sc.TargetPath = target
        sc.Arguments = args
        sc.WorkingDirectory = workdir
        sc.Description = f"{APP_NAME} - GPU and VRAM widget"
        # A frozen exe carries its own icon; only point at the .ico when the
        # source tree (and therefore that file) is actually present.
        if not is_frozen() and icon.exists():
            sc.IconLocation = str(icon)
        sc.WindowStyle = 7  # minimized -- nothing should flash on login
        sc.Save()
    except Exception:  # pragma: no cover - COM failure
        return False
    return path.exists()
