"""Tests for the Start-with-Windows plumbing.

Nothing here touches the real Startup folder -- only the pure decisions about
*what* would be written are exercised.
"""

import sys
from pathlib import Path

import pytest

from vramhog import APP_NAME, autostart


def test_shortcut_is_named_after_the_app():
    assert autostart.SHORTCUT_NAME == f"{APP_NAME}.lnk"


def test_not_frozen_under_pytest():
    assert autostart.is_frozen() is False


def test_source_launch_uses_pythonw_and_the_repo_root():
    target, args, workdir = autostart.launch_target()

    # pythonw, not python: a console window must not flash up at login.
    assert Path(target).name.lower() == "pythonw.exe"
    # The repo root has to be the working directory or `-m` cannot resolve.
    assert args == "-m vramhog.main"
    assert (Path(workdir) / "vramhog" / "main.py").exists()


def test_frozen_launch_points_at_the_exe_itself(monkeypatch, tmp_path):
    exe = tmp_path / "VRAMHog.exe"
    exe.write_text("")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))

    target, args, workdir = autostart.launch_target()

    assert Path(target) == exe.resolve()
    assert args == ""
    assert Path(workdir) == exe.parent.resolve()


def test_set_enabled_is_false_when_there_is_no_startup_folder(monkeypatch):
    """A locked-down profile should report failure, never raise."""
    monkeypatch.setattr(autostart, "shortcut_path", lambda: None)
    assert autostart.set_enabled(True) is False


def test_disabling_a_missing_shortcut_is_not_an_error(monkeypatch, tmp_path):
    monkeypatch.setattr(autostart, "shortcut_path", lambda: tmp_path / "nope.lnk")
    assert autostart.set_enabled(False) is False


def test_is_enabled_follows_the_file(monkeypatch, tmp_path):
    p = tmp_path / f"{APP_NAME}.lnk"
    monkeypatch.setattr(autostart, "shortcut_path", lambda: p)
    assert autostart.is_enabled() is False
    p.write_text("")
    assert autostart.is_enabled() is True
