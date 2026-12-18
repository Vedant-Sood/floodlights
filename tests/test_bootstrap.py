from pathlib import Path

from typer.testing import CliRunner

from floodlight.cli import app
from floodlight.config import load_settings


def test_configuration_overrides(monkeypatch, tmp_path: Path):
    config = tmp_path / "settings.yaml"
    config.write_text("camera: {width: 320, fps: 10}", encoding="utf-8")
    monkeypatch.setenv("FLOODLIGHT_CAMERA__WIDTH", "480")
    settings = load_settings(config)
    assert (settings.camera.width, settings.camera.fps) == (480, 10)


def test_cli_entrypoint():
    result = CliRunner().invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "doctor" in result.output


def test_packaged_configuration_matches_example():
    assert load_settings() == load_settings(Path("config/default.yaml"))
