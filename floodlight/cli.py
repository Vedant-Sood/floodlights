"""Desktop command-line entry points for the hazard prototype."""

import asyncio
import logging
import os
import subprocess
from pathlib import Path
from typing import Annotated

import httpx
import typer
import yaml

from floodlight.calibration_profile import read_profile
from floodlight.config import Settings, Speech, load_settings
from floodlight.core.calibration import CameraCalibration
from floodlight.core.types import Announcement, Severity
from floodlight.io.audio_out import AudioOut, DesktopTTS, NullTTS
from floodlight.io.earcons import output_rate, stereo, synthesize
from floodlight.io.offline import protect_offline_process
from floodlight.io.replay import monotonic_ms
from floodlight.logging_setup import configure_logging
from floodlight.messages import message
from floodlight.models.download import pull, verified
from floodlight.models.registry import ModelSpec, model_cache, registry

app = typer.Typer(no_args_is_help=True, help="Floodlight on-device hazard alerts.")
models = typer.Typer(no_args_is_help=True, help="Manage local ONNX models.")
app.add_typer(models, name="models")


def _settings(config: Path | None) -> Settings:
    try:
        return load_settings(config)
    except (ValueError, OSError, yaml.YAMLError) as error:
        text = message("config_error")
        typer.echo(f"{text} ({type(error).__name__})", err=True)
        try:
            process = DesktopTTS(Speech()).speak(text)
            process.wait(timeout=4)
        except OSError:
            pass
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=1)
        except Exception as failure:
            logging.getLogger("floodlight.cli").warning(
                "Configuration error speech exited (%s).", type(failure).__name__
            )
        raise typer.Exit(2) from error


def _selected(model_id: str | None) -> list[ModelSpec]:
    entries = registry()
    if model_id is None:
        return list(entries.values())
    if model_id in entries:
        return [entries[model_id]]
    raise typer.BadParameter(f"Choose one of: {', '.join(entries)}.", param_hint="--id")


def _report_models(model_id: str | None) -> bool:
    result = True
    for spec in _selected(model_id):
        path = spec.path(model_cache())
        valid = verified(path, spec)
        typer.echo(f"{spec.id}: {'verified' if valid else 'missing or invalid'}")
        result &= valid
    return result


@models.command("list")
def list_models() -> None:
    """List model licenses, expected byte sizes, and installed status."""
    for spec in _selected(None):
        status = "installed" if spec.path(model_cache()).is_file() else "missing"
        typer.echo(f"{spec.id}: {spec.license}, {spec.size_bytes} bytes, {status}")


@models.command("pull")
def pull_models(model_id: Annotated[str | None, typer.Option("--id")] = None) -> None:
    """Download selected models and verify their SHA-256."""
    with httpx.Client(timeout=25) as client:
        for spec in _selected(model_id):
            try:
                pull(spec, model_cache(), client)
            except (ValueError, OSError, httpx.HTTPError) as error:
                typer.echo(f"{spec.id}: download failed ({type(error).__name__}).", err=True)
                raise typer.Exit(1) from error
            typer.echo(f"{spec.id}: verified")


@models.command("verify")
def verify_models(model_id: Annotated[str | None, typer.Option("--id")] = None) -> None:
    """Check cached weights without downloading."""
    if not _report_models(model_id):
        raise typer.Exit(1)


@app.command()
def doctor(config: Path | None = None, tone: bool = False, probe_camera: bool = False) -> None:
    """Inspect providers, model files, devices, and optionally play a test tone."""
    import cv2
    import onnxruntime

    settings = _settings(config)
    typer.echo(message("safety"))
    typer.echo(f"OpenCV {cv2.__version__}; configured camera {settings.camera.source}")
    if probe_camera:
        camera = cv2.VideoCapture(settings.camera.source)
        try:
            typer.echo("Camera opened." if camera.isOpened() else "Camera unavailable.")
        finally:
            camera.release()
    typer.echo(f"ONNX providers: {', '.join(onnxruntime.get_available_providers())}")
    _report_models(None)
    if not os.environ.get("FLOODLIGHT_GOOGLE_MAPS_KEY"):
        typer.echo("Google Maps API key is missing. Online routing is pending Wave 2.")
    try:
        import sounddevice as sd
    except (OSError, ImportError) as error:
        typer.echo(f"Audio library unavailable ({type(error).__name__}).", err=True)
        return
    try:
        devices = sd.query_devices()
        typer.echo(str(devices) if len(devices) else "No audio devices detected.")
        if tone:
            device = None if settings.audio.output == "default" else settings.audio.output
            rate = output_rate(device)
            sd.play(stereo(synthesize(rate)["ack"], None), rate, blocking=True, device=device)
    except (sd.PortAudioError, ValueError, OSError) as error:
        typer.echo(f"Audio device discovery or tone failed ({type(error).__name__}).", err=True)


@app.command()
def run(
    camera: int | None = None,
    video: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    mic: str | None = None,
    audio: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    max_seconds: Annotated[float, typer.Option(min=0.1, max=3600.0)] = 60,
    config: Path | None = None,
) -> None:
    """Run live or replay hazards for a bounded duration."""
    from floodlight.app import DesktopPipeline, Inputs, model_processors

    protect_offline_process()

    if camera is not None and video is not None:
        raise typer.BadParameter("Choose --camera or --video.")
    if mic is not None and audio is not None:
        raise typer.BadParameter("Choose --mic or --audio.")
    settings = _settings(config)
    configure_logging()
    required = ["detector", "audio"]
    if settings.hazards.terrain.enabled:
        required.append("depth")
    manifest = registry()
    for name in required:
        spec = manifest[name]
        if not verified(spec.path(model_cache()), spec):
            typer.echo(
                f"{name} missing or invalid. Run floodlight models pull --id {name}.", err=True
            )
    mic_name = mic if mic is not None else settings.audio.input
    mic_source: int | str | None = None if mic_name == "default" else mic_name
    if mic_name.isdecimal():
        mic_source = int(mic_name)

    def emit(text: str) -> None:
        typer.echo(text)

    remaining = max_seconds
    for attempt in range(2):
        tts = NullTTS() if settings.speech.engine == "null" else DesktopTTS(settings.speech)
        output = AudioOut(settings.audio, tts, emit)
        processors = model_processors(settings, model_cache())
        sources = Inputs(
            video
            if video is not None
            else (camera if camera is not None else settings.camera.source),
            audio if audio is not None else mic_source,
        )
        pipeline = DesktopPipeline(settings, sources, processors, output, monotonic_ms)
        start = monotonic_ms()
        try:
            asyncio.run(pipeline.run(remaining))
            if pipeline.unavailable and video is None and audio is None:
                emit(message("fatal"))
                raise typer.Exit(1)
            return
        except typer.Exit:
            raise
        except KeyboardInterrupt:
            return
        except Exception as error:
            logger = logging.getLogger("floodlight.cli")
            logger.error("Hazard pipeline stopped (%s).", type(error).__name__)
            remaining -= (monotonic_ms() - start) / 1000
            if attempt or remaining <= 0.1:
                emit(message("fatal"))
                raise typer.Exit(1) from error
            now = monotonic_ms()
            output.start(
                Announcement(
                    message("restarting"),
                    Severity.CRITICAL,
                    None,
                    None,
                    "restarting",
                    True,
                    now + 2000,
                ),
                now,
            )


@app.command()
def calibrate(
    config: Path | None = None,
    write_profile: Path | None = None,
    validate_profile: Path | None = None,
) -> None:
    """Validate a measured profile or create an approximate profile to edit."""
    from dataclasses import asdict

    settings = _settings(config)
    camera = settings.camera
    if write_profile is not None and validate_profile is not None:
        raise typer.BadParameter("Choose --write-profile or --validate-profile.")
    try:
        if validate_profile is not None:
            profile = read_profile(validate_profile)
            compatible = profile.matches(
                camera.width,
                camera.height,
                f"camera:{camera.source}",
                camera.height_m,
                camera.pitch_deg,
                camera.roll_deg,
            )
            typer.echo(
                f"Calibration profile: {profile.quality}. "
                f"Current camera and mount match: {compatible}."
            )
            if not compatible:
                raise typer.Exit(1)
        elif write_profile is not None:
            profile = CameraCalibration.approximate(
                camera.width,
                camera.height,
                camera.hfov_deg,
                camera.height_m,
                camera.pitch_deg,
                f"camera:{camera.source}",
                camera.roll_deg,
            )
            with write_profile.open("x", encoding="utf-8") as target:
                yaml.safe_dump(asdict(profile), target, sort_keys=False)
            typer.echo(
                "Approximate profile written. Use measured calibration for ground-plane estimates."
            )
        else:
            typer.echo(
                "Use --write-profile PATH or --validate-profile PATH. See docs/CALIBRATION.md."
            )
    except (OSError, ValueError, yaml.YAMLError) as error:
        typer.echo(f"Calibration profile error ({type(error).__name__}).", err=True)
        raise typer.Exit(2) from error


def _play_tone(settings: Settings, lesson: str) -> None:
    try:
        import sounddevice as sd

        device = None if settings.audio.output == "default" else settings.audio.output
        try:
            rate = output_rate(device)
            sd.play(stereo(synthesize(rate)[lesson], None), rate, device=device, blocking=True)
        except sd.PortAudioError as error:
            raise OSError("Audio device failed.") from error
    except (RuntimeError, OSError, ImportError, ValueError) as error:
        typer.echo(message("assistance_unavailable"), err=True)
        raise typer.Exit(1) from error


@app.command("output-test")
def test_output(config: Path | None = None) -> None:
    """Play a test earcon and ask the listener to confirm they heard it."""
    protect_offline_process()
    settings = _settings(config)
    _play_tone(settings, "ack")
    typer.echo("The audio driver finished the tone. Confirm you heard it before relying on alerts.")


@app.command()
def training(
    lesson: Annotated[str, typer.Option(help="Earcon name to hear.")] = "critical",
    config: Path | None = None,
) -> None:
    """Hear a named practice alert without activating camera or microphone."""
    protect_offline_process()
    settings = _settings(config)
    tones = synthesize()
    if lesson not in tones:
        raise typer.BadParameter("Choose one of: " + ", ".join(tones))
    text = message("training_inactive") + " " + message("training_" + lesson)
    typer.echo(text)
    if settings.speech.engine != "null":
        try:
            process = DesktopTTS(settings.speech).speak(text)
            if process.wait(timeout=min(45, 5 + 75 * len(text.split()) / settings.speech.rate_wpm)):
                typer.echo(message("speech_lost"), err=True)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=1)
            typer.echo(message("speech_lost"), err=True)
        except OSError:
            typer.echo(message("speech_lost"), err=True)
    _play_tone(settings, lesson)


def _exercise(
    config: Path | None, max_seconds: float, report: Path | None = None, *, repeats: bool = False
) -> None:
    from floodlight.exercise import exercise

    protect_offline_process()
    settings = _settings(config)
    if not _report_models(None):
        typer.echo("Install the missing models with floodlight models pull.", err=True)
        raise typer.Exit(1)
    typer.echo(message("demo_inactive"))
    configure_logging()
    outcome = exercise(settings, max_seconds, emit=typer.echo, repeats=repeats, report=report)
    typer.echo(f"Generated replay finished in {outcome['duration_ms']} ms.")
    if report is not None:
        typer.echo(f"Saved measurements to {report}.")


@app.command()
def demo(
    config: Path | None = None, max_seconds: Annotated[float, typer.Option(min=3, max=60)] = 8
) -> None:
    """Play an offline generated scenario through the actual ONNX hazard pipeline."""
    _exercise(config, max_seconds)


@app.command()
def bench(
    config: Path | None = None,
    max_seconds: Annotated[float, typer.Option(min=3, max=60)] = 8,
    report: Path = Path("reports/bench.json"),
) -> None:
    """Measure the real-model pipeline using generated audio and video."""
    _exercise(config, max_seconds, report)


@app.command()
def soak(
    config: Path | None = None,
    max_seconds: Annotated[float, typer.Option(min=3, max=3600)] = 15,
    report: Path = Path("reports/soak.json"),
) -> None:
    """Repeat bounded real-model pipeline startups and record diagnostics."""
    _exercise(config, max_seconds, report, repeats=True)


if __name__ == "__main__":
    app()
