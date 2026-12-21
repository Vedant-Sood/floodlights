"""Desktop command-line entry points for the hazard prototype."""

import asyncio
import logging
import os
import subprocess
import sys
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
from floodlight.storage.face_store import FaceStore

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
    entries = registry(optional=model_id is not None, multimodal=model_id is not None)
    if model_id == "vlm":
        return [entry for name, entry in entries.items() if name.startswith("smol_")]
    if model_id is None:
        return list(entries.values())
    if model_id == "voice":
        return [entries[name] for name in ("voice", "decoder", "vocab")]
    if model_id in entries:
        return [entries[model_id]]
    raise typer.BadParameter(f"Choose one of: vlm, {', '.join(entries)}.", param_hint="--id")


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
    for spec in registry(optional=True, multimodal=True).values():
        status = "installed" if spec.path(model_cache()).is_file() else "missing"
        typer.echo(f"{spec.id}: {spec.license}, {spec.size_bytes} bytes, {status}")


@models.command("pull")
def pull_models(model_id: Annotated[str | None, typer.Option("--id")] = None) -> None:
    """Download core models, or use --id voice or --id vlm for optional bundles."""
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
        typer.echo("Google Maps key missing. Saved routes work offline.")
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


@app.command("mic-list")
def mic_list() -> None:
    """List PipeWire capture choices without recording or changing desktop settings."""
    from floodlight.io.linux_mic import sources

    protect_offline_process()
    try:
        inputs = sources()
    except (OSError, subprocess.SubprocessError, ValueError):
        typer.echo("Cannot list PipeWire inputs. Check pw-dump or run floodlight doctor.", err=True)
        raise typer.Exit(1) from None
    if not inputs:
        typer.echo("No PipeWire inputs. Check headset profile and permissions.", err=True)
        raise typer.Exit(1)
    for source in inputs:
        typer.echo(f"{source.description}  --mic pw-record:{source.name}")
    if sum(source.internal for source in inputs) == 1:
        typer.echo("Built-in microphone candidate: --mic pw-record:built-in")
    typer.echo("System default input: --mic pw-record")


@app.command("mic-test")
def mic_test(mic: str | None = None, config: Path | None = None, voice: bool = False) -> None:
    """Test the live capture adapter without opening the camera or storing sound."""
    from contextlib import closing
    from threading import Event, Thread

    import numpy as np

    from floodlight.core.hazards.audio import loudness_db
    from floodlight.io.audio_source import HOP, microphone

    protect_offline_process()
    name = mic if mic is not None else _settings(config).audio.input
    device = None if name == "default" else int(name) if name.isdecimal() else name
    stop = Event()
    levels: list[float] = []
    errors: list[str] = []
    formats: list[tuple[int, int]] = []
    speech: list[np.ndarray] = []
    previous: int | None = None
    if voice and not _report_models("voice"):
        typer.echo("Install voice files with floodlight models pull --id voice.", err=True)
        raise typer.Exit(1)

    def opened(stamp: int, rate: int, channels: int) -> None:
        if not formats:
            formats.append((rate, channels))

    def measure() -> None:
        nonlocal previous
        try:
            with closing(microphone(device, monotonic_ms, stop, on_read=opened)) as source:
                for window in source:
                    if previous is not None and previous != window.segment:
                        speech.clear()
                        levels.clear()
                    previous = window.segment
                    if voice:
                        speech.append(window.pcm16k[-HOP:] if speech else window.pcm16k)
                    levels.append(loudness_db(window.pcm16k - window.pcm16k.mean()))
                    if len(levels) == 7:
                        break
        except Exception as error:
            code = error.args[1] if len(error.args) > 1 and isinstance(error.args[1], int) else None
            errors.append(type(error).__name__ + (f" ({code})" if code is not None else ""))

    pipewire = name.partition(":")[0] == "pw-record"
    backend = "PipeWire via pw-record" if pipewire else "PortAudio"
    typer.echo(f"Input backend: {backend}.")
    if voice:
        typer.echo("Say status once in the next four seconds. No command will run.")
    else:
        typer.echo("Speak for four seconds. Testing audio input only.")
    thread = Thread(target=measure, daemon=True)
    thread.start()
    try:
        thread.join(timeout=8)
    finally:
        stop.set()
        thread.join(timeout=1)
    if thread.is_alive() or errors or len(levels) != 7:
        reason = errors[0] if errors else "capture timed out or stopped"
        typer.echo(f"Microphone test failed ({reason}). Check input permissions.", err=True)
        if sys.platform.startswith("linux"):
            if pipewire:
                typer.echo("Check pw-record, wpctl status and floodlight mic-list.", err=True)
            else:
                typer.echo("Try floodlight mic-test --mic pw-record on PipeWire.", err=True)
        raise typer.Exit(1)
    rate, channels = formats[0]
    typer.echo(f"Input {rate} Hz, {channels} channel(s). Window levels in dBFS")
    typer.echo(" ".join(f"{level:.1f}" for level in levels))
    if max(levels) < -85:
        typer.echo("Very quiet input. Check mute, volume and selected device.", err=True)
        raise typer.Exit(1)
    if voice:
        from floodlight.core.intents import parse
        from floodlight.models.adapters.commands import transcribe

        try:
            matched = parse(transcribe(np.concatenate(speech))).action == "status"
        except Exception as error:
            typer.echo(f"Capture worked. Voice model failed ({type(error).__name__}).", err=True)
            raise typer.Exit(1) from error
        if not matched:
            typer.echo("Capture worked. Status was not recognized. Try again or type it.", err=True)
            raise typer.Exit(1)
        typer.echo("Status recognized. No command executed.")


@app.command()
def run(
    camera: int | None = None,
    video: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    mic: str | None = None,
    no_mic: Annotated[
        bool,
        typer.Option("--no-mic", help="Disable microphone, sound detection and voice commands."),
    ] = False,
    audio: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    max_seconds: Annotated[float, typer.Option(min=0.1, max=3600.0)] = 60,
    config: Path | None = None,
    interactive: bool = False,
    multimodal: Annotated[
        bool,
        typer.Option("--multimodal", help="Enable experimental offline 'look closer' snapshots."),
    ] = False,
    route: Path | None = None,
    gps: Path | None = None,
    latlon: str | None = None,
    port: str | None = None,
    provider: str = "saved",
    passphrase: bool = False,
    enroll_name: str | None = None,
) -> None:
    """Run live or replay hazards for a bounded duration."""
    from floodlight.app import DesktopPipeline, Inputs, model_processors
    from floodlight.navigation import Navigation
    from floodlight.workers.assistant import Assistant

    if provider == "saved":
        protect_offline_process()
    elif provider not in {"google", "osm"} or not interactive:
        raise typer.BadParameter("Online maps require --interactive and --provider google or osm.")

    if multimodal and not interactive:
        raise typer.BadParameter("Use --multimodal with --interactive and request 'look closer'.")
    if camera is not None and video is not None:
        raise typer.BadParameter("Choose --camera or --video.")
    if no_mic and (mic is not None or audio is not None):
        raise typer.BadParameter("Use --no-mic without --mic or --audio.")
    if mic is not None and audio is not None:
        raise typer.BadParameter("Choose --mic or --audio.")
    settings = _settings(config)
    if enroll_name and (not settings.people.enabled or not interactive or video or audio or gps):
        raise typer.BadParameter("Enrollment needs live interactive mode and people.enabled.")
    enabled = interactive or any((route, gps, latlon, port, settings.people.enabled))
    store = _unlock(passphrase) if settings.people.enabled else None
    configure_logging()
    required = ["detector"] if no_mic else ["detector", "audio"]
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
        assistant = None
        if enabled:
            try:
                nav = Navigation(route, gps, latlon, port, provider)
            except Exception as error:
                raise typer.BadParameter(
                    "Check saved route and choose one valid location source."
                ) from error
            assistant = Assistant(
                settings,
                nav,
                store,
                interactive,
                bool(video or audio or gps),
                multimodal=multimodal,
            )
            assistant.display = emit
            if enroll_name:
                assistant.commands.put("enroll " + enroll_name)
        processors = model_processors(settings, model_cache(), assistant=assistant)
        sources = Inputs(
            video
            if video is not None
            else (camera if camera is not None else settings.camera.source),
            audio if audio is not None else mic_source,
            no_mic=no_mic,
        )
        pipeline = DesktopPipeline(
            settings, sources, processors, output, monotonic_ms, assistant=assistant
        )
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
            if enabled or attempt or remaining <= 0.1:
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
    from floodlight.exercise_supervisor import run_supervised

    protect_offline_process()
    settings = _settings(config)
    if not _report_models(None):
        typer.echo("Install the missing models with floodlight models pull.", err=True)
        if report is not None:
            typer.echo(
                "No current report saved; any existing file is from an earlier run.", err=True
            )
        raise typer.Exit(1)
    typer.echo(message("demo_inactive"))
    configure_logging()
    try:
        outcome = run_supervised(settings, max_seconds, repeats=repeats, report=report)
    except Exception as error:
        typer.echo(f"Generated replay incomplete ({type(error).__name__}).", err=True)
        if report is not None:
            typer.echo(
                "No current report saved; any existing file is from an earlier run.", err=True
            )
        raise typer.Exit(1) from error
    typer.echo(f"Generated replay finished in {outcome['duration_ms']} ms.")
    aggregate = outcome["aggregate"]
    assert isinstance(aggregate, dict)
    typer.echo(
        f"Cycles {aggregate['cycle_count']}; unhealthy cycles {aggregate['unhealthy_cycles']}. "
        f"Accepted vision results {aggregate['accepted_vision_results']} over "
        f"{aggregate['estimated_replay_ms']} ms estimated replay: "
        f"{aggregate['accepted_vision_results_per_second']} results/s. "
        "Acoustic delivery unverified."
    )
    typer.echo("Replay time is estimated and may include startup and shutdown.")
    if "supervisor" in outcome:
        typer.echo(
            f"Exercise worker failed: {outcome['supervisor']}; report is incomplete.", err=True
        )
    if report is not None:
        typer.echo(f"Saved {outcome['status']} measurements to {report}.")
    if outcome["status"] != "completed":
        typer.echo("Replay diagnostics are degraded or incomplete; inspect cycle issues.", err=True)
        raise typer.Exit(1)


@app.command()
def demo(
    config: Path | None = None, max_seconds: Annotated[float, typer.Option(min=3, max=60)] = 8
) -> None:
    """Play an offline generated scenario through the actual ONNX hazard pipeline."""
    _exercise(config, max_seconds)


@app.command("eval")
def evaluate_events(
    dataset: Annotated[Path | None, typer.Argument(exists=True, file_okay=False)] = None,
    generated: Annotated[
        bool, typer.Option("--generated", help="Use temporary generated development inputs.")
    ] = False,
    config: Path | None = None,
    max_seconds: Annotated[float, typer.Option(min=1, max=3600)] = 60,
    report: Path | None = None,
) -> None:
    """Score offline hazard dispatches for a dataset or --generated inputs."""
    import tempfile

    from floodlight.replay_eval import EvaluationError, evaluate

    if (dataset is None) != generated:
        raise typer.BadParameter("Select exactly one dataset directory or --generated.")
    protect_offline_process()
    settings = _settings(config)
    typer.echo(message("evaluation_inactive"))
    destination = report or Path("reports/eval.json" if generated else "reports/local-eval.json")
    try:
        if dataset is None:
            from floodlight.demo import generate_scenarios

            with tempfile.TemporaryDirectory(prefix="floodlight-eval-") as tmp:
                generate_scenarios(Path(tmp))
                result = evaluate(settings, Path(tmp), destination, max_seconds, generated=True)
        else:
            result = evaluate(settings, dataset, destination, max_seconds, generated=False)
    except EvaluationError as error:
        typer.echo(f"Evaluation incomplete. {error} No scores published.", err=True)
        raise typer.Exit(1) from error
    except FileNotFoundError as error:
        typer.echo(
            "Missing models or inputs. Check the dataset and run floodlight models verify.",
            err=True,
        )
        raise typer.Exit(1) from error
    except (ValueError, OSError, RuntimeError) as error:
        typer.echo(
            "Evaluation incomplete. Check labels, video, 16 kHz WAV, report path "
            "and --max-seconds. No scores published.",
            err=True,
        )
        raise typer.Exit(1) from error
    scores = result["scores"]
    typer.echo(
        f"{result['scenarios']} scenarios, {result['degraded_scenarios']} degraded. "
        f"Matched {scores['matched']} of {scores['events']} labelled events. "
        f"Late matches {scores['late']}. Duplicates {scores['duplicates']}."
    )
    if scores["critical_events"]:
        typer.echo(
            f"Critical events {scores['critical_events']}. "
            f"Missed {scores['missed_critical']}. Late {scores['late_critical']}."
        )
    else:
        typer.echo("No critical labels. Critical recall was not evaluated.")
    typer.echo(f"Saved dispatch measurements to {destination}.")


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


people = typer.Typer(no_args_is_help=True, help="Manage encrypted, consented templates.")
app.add_typer(people, name="people")


def _unlock(passphrase: bool) -> FaceStore:
    from floodlight.storage.face_store import unlock

    try:
        return unlock(passphrase)
    except Exception as error:
        typer.echo(
            "Cannot unlock people. Check OS keyring or original --passphrase.",
            err=True,
        )
        raise typer.Exit(1) from error


@people.command("list")
def people_list(passphrase: bool = False) -> None:
    """List locally enrolled names."""
    protect_offline_process()
    typer.echo(", ".join(sorted(_unlock(passphrase).people)) or "No enrollments.")


@people.command("forget")
def people_forget(name: str, passphrase: bool = False) -> None:
    """Confirm deletion of one person's templates."""
    if name.casefold() == "everyone":
        raise typer.BadParameter("Use forget-all to delete all templates.")
    _forget(name, passphrase)


@people.command("forget-all")
def forget_all(passphrase: bool = False) -> None:
    """Confirm deletion of every template."""
    _forget("everyone", passphrase)


def _forget(name: str, passphrase: bool) -> None:
    protect_offline_process()
    store = _unlock(passphrase)
    typer.confirm("Delete " + name + " from this store?", abort=True)
    try:
        typer.echo("Deleted." if store.forget(name) else "No matching entries.")
    except (OSError, ValueError) as error:
        typer.echo("Store update failed. Reopen and check entries.", err=True)
        raise typer.Exit(1) from error


@app.command()
def enroll(
    name: Annotated[str, typer.Option()],
    config: Path | None = None,
    passphrase: bool = False,
    max_seconds: Annotated[float, typer.Option(min=5, max=120)] = 45,
) -> None:
    """Start the live enrollment dialogue. Type confirm only after informed consent."""
    run(
        config=config,
        interactive=True,
        passphrase=passphrase,
        enroll_name=name,
        max_seconds=max_seconds,
    )


@app.command()
def nav(
    route: Path | None = None,
    to: str | None = None,
    provider: str = "saved",
    gps: Path | None = None,
    latlon: str | None = None,
    port: str | None = None,
    choice: Annotated[int | None, typer.Option(min=1, max=3)] = None,
    speed: Annotated[float, typer.Option(min=0.1, max=100)] = 1,
    max_seconds: Annotated[float, typer.Option(min=0.1, max=3600)] = 30,
) -> None:
    """Text route exercise without hazard detection. Online providers require explicit selection."""
    from threading import Event

    from floodlight.navigation import Navigation

    if provider == "saved":
        protect_offline_process()
    if (
        not any((gps, latlon, port))
        or (provider == "saved" and not route)
        or (provider != "saved" and not to)
    ):
        raise typer.BadParameter("Choose --gps, --latlon or --port and a --route or online --to.")
    stop = Event()
    typer.echo("Route exercise. Live hazard detection inactive.")
    try:
        session = Navigation(route, gps, latlon, port, provider, speed)
        typer.echo(session.start(stop))
        end = monotonic_ms() + max_seconds * 1000
        while not session.current() and monotonic_ms() < end and not session.failed:
            stop.wait(0.05)
        if not session.current():
            raise ValueError("No fix.")
        if to:
            typer.echo(asyncio.run(session.request("navigate", to)))
            if provider != "saved":
                if not choice:
                    typer.echo("Repeat with --choice NUMBER to select a destination.")
                    return
                typer.echo(asyncio.run(session.request("choose", str(choice))))
        if not session.guide:
            raise ValueError("No route.")
        while monotonic_ms() < end:
            messages = session.tick()
            for text in messages:
                typer.echo(text)
            if session.location:
                if not messages:
                    typer.echo(session.next_turn())
                break
            if session.failed:
                raise ValueError("Location lost.")
            if session.guide.arrived:
                break
            stop.wait(0.03)
    except Exception as error:
        typer.echo(
            "Guidance unavailable. Check location, route and provider configuration.", err=True
        )
        raise typer.Exit(1) from error
    finally:
        stop.set()


@app.command("inspect-view")
def inspect_view(
    video: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    camera: int | None = None,
    config: Path | None = None,
    max_seconds: Annotated[float, typer.Option(min=1, max=120)] = 10,
) -> None:
    """Show detector output and rule candidates. No live alerts or recording."""
    from threading import Event

    from floodlight.app import model_processors, quality
    from floodlight.io.frame_source import frames
    from floodlight.io.replay import ReplayClock
    from floodlight.navigation import Navigation
    from floodlight.workers.assistant import Assistant

    protect_offline_process()
    if video and camera is not None:
        raise typer.BadParameter("Choose either video or camera.")
    settings = _settings(config)
    typer.echo("Diagnostic only. Live assistance inactive. Scores are uncalibrated.")
    observer = Assistant(settings, Navigation(), None, False, True)
    try:
        process = model_processors(settings, model_cache(), assistant=observer).vision()
        start = monotonic_ms()
        source = video if video else (camera if camera is not None else settings.camera.source)
        stream = frames(
            source, settings.camera, monotonic_ms, Event(), ReplayClock(start, monotonic_ms)
        )
        last = -1000
        try:
            for frame in stream:
                if monotonic_ms() - start >= 1000 * max_seconds:
                    break
                hazards, _ = process(frame)
                if frame.t_ms - last < 500:
                    continue
                last = frame.t_ms
                snapshot = observer.scene
                issue = quality(frame.image)
                if issue or not snapshot or snapshot[0].t_ms != frame.t_ms:
                    typer.echo(f"Unable to assess ({issue or 'expired frame'}).")
                    continue
                labels = ", ".join(f"{d.label} {d.score:.2f}" for d in snapshot[1]) or "none"
                rules = ", ".join(h.kind.value for h in hazards) or "none"
                typer.echo(f"Detected {labels} | rule candidates {rules}")
        finally:
            stream.close()
    except Exception as error:
        typer.echo("Diagnostic failed. Verify the detector model and camera or video.", err=True)
        raise typer.Exit(1) from error


if __name__ == "__main__":
    app()
