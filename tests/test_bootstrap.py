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


def test_calibration_cli_preserves_mount_roll(tmp_path):
    config = tmp_path / "settings.yaml"
    config.write_text("camera: {roll_deg: 9}", encoding="utf-8")
    profile = tmp_path / "camera.yaml"
    args = ["calibrate", "--config", str(config)]
    runner = CliRunner()
    assert runner.invoke(app, [*args, "--write-profile", str(profile)]).exit_code == 0
    assert runner.invoke(app, [*args, "--validate-profile", str(profile)]).exit_code == 0


def test_output_test_handles_portaudio_error(monkeypatch):
    import sys
    from types import SimpleNamespace

    class DeviceError(Exception):
        pass

    def fail(*args, **kwargs):
        raise DeviceError()

    monkeypatch.setitem(
        sys.modules, "sounddevice", SimpleNamespace(play=fail, PortAudioError=DeviceError)
    )
    monkeypatch.setattr("floodlight.cli.protect_offline_process", lambda: None)
    result = CliRunner().invoke(app, ["output-test"])
    assert result.exit_code == 1
    assert "Hazard assistance unavailable" in result.output
