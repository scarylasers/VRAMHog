"""Config loading, including the carry-over from the pre-1.0 `gpu-monitor` name."""

import json

from vramhog import main as app_main


def test_defaults_when_no_config_exists(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    cfg = app_main.load_config()
    assert cfg == app_main.DEFAULTS


def test_current_config_is_read(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    d = tmp_path / "VRAMHog"
    d.mkdir()
    (d / "config.json").write_text(json.dumps({"x": 11, "y": 22}), encoding="utf-8")

    cfg = app_main.load_config()
    assert (cfg["x"], cfg["y"]) == (11, 22)
    assert cfg["interval_ms"] == app_main.DEFAULTS["interval_ms"]  # defaults fill gaps


def test_legacy_config_is_carried_over(monkeypatch, tmp_path):
    """Upgrading in place must not lose the user's window position."""
    monkeypatch.setenv("APPDATA", str(tmp_path))
    old = tmp_path / app_main.LEGACY_CONFIG_DIR
    old.mkdir()
    (old / "config.json").write_text(
        json.dumps({"x": 500, "compact": True}), encoding="utf-8"
    )

    cfg = app_main.load_config()
    assert cfg["x"] == 500
    assert cfg["compact"] is True


def test_current_config_wins_over_legacy(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    for name, x in ((app_main.LEGACY_CONFIG_DIR, 500), ("VRAMHog", 900)):
        d = tmp_path / name
        d.mkdir()
        (d / "config.json").write_text(json.dumps({"x": x}), encoding="utf-8")

    assert app_main.load_config()["x"] == 900


def test_corrupt_config_falls_back_to_defaults(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    d = tmp_path / "VRAMHog"
    d.mkdir()
    (d / "config.json").write_text("{not json", encoding="utf-8")

    assert app_main.load_config() == app_main.DEFAULTS
