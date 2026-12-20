"""Input faults must leave the keyboard and non-audio commands usable."""

import io
import time
from threading import Event

import numpy as np
import pytest
from typer.testing import CliRunner

from floodlight.cli import app
from floodlight.config import Settings
from floodlight.core.types import AudioWindow
from floodlight.navigation import Navigation
from floodlight.workers.assistant import Assistant


@pytest.fixture(autouse=True)
def isolate_cli_audit_hook(monkeypatch):
    # The production hook is process-wide and permanent. Test offline policy
    # in its dedicated subprocess tests, not the shared pytest interpreter.
    monkeypatch.setattr("floodlight.cli.protect_offline_process", lambda: None)


def test_keyboard_during_voice_capture(monkeypatch):
    assistant = Assistant(Settings(), Navigation(), None, True, False)
    entered, release = Event(), Event()

    def recognize(pcm):
        entered.set()
        release.wait(3)
        return "quiet mode"

    monkeypatch.setattr("floodlight.workers.assistant.transcribe", recognize)
    monkeypatch.setattr("floodlight.workers.assistant.monotonic_ms", lambda: 1000)

    def collect(seconds):
        for i in range(1, 10):
            assistant.audio.put(AudioWindow(1000 + 480 * i, np.ones(15360, np.float32)))
        return False

    monkeypatch.setattr(assistant.voice_cancel, "wait", collect)
    monkeypatch.setattr(assistant.cued, "wait", lambda _: True)
    monkeypatch.setattr("sys.stdin", io.StringIO("\n"))
    assistant.start()
    try:
        assert entered.wait(2)
        monkeypatch.setattr("sys.stdin", io.StringIO("status\n"))
        assistant._keyboard()
        end = time.monotonic() + 1
        while time.monotonic() < end:
            if any("offline" in r.text for r in assistant.replies.drain()):
                break
            time.sleep(0.01)
        else:
            raise AssertionError("Keyboard blocked behind recognition")
        release.set()
        assistant.voice.join(timeout=1)
        assert not assistant.voice.is_alive()
        assert not assistant.spoken.drain()
        assert not assistant.muted_until
    finally:
        release.set()
        assistant.close()


def test_voice_off_and_replay_keyboard():
    for replay in (True, False):
        worker = Assistant(Settings(), Navigation(), None, True, replay)
        worker.mic_available = False
        assert "type" in worker.handle("listen").lower()
        assert "offline" in worker.handle("status")
        assert not worker.listening


def test_mic_test(monkeypatch):
    def capture(device, clock, stop, *, on_read):
        assert device == 12
        for _ in range(60):
            on_read(clock(), 48000, 1)
            yield AudioWindow(clock(), np.tile(np.array([-0.2, 0.2], np.float32), 7680))

    monkeypatch.setattr("floodlight.io.audio_source.microphone", capture)
    result = CliRunner().invoke(app, ["mic-test", "--mic", "12"])
    assert result.exit_code == 0, result.output
    assert "48000" in result.output and "dBFS" in result.output


def test_silence_is_not_an_open_failure(monkeypatch):
    def capture(device, clock, stop, *, on_read):
        for _ in range(7):
            on_read(clock(), 16000, 1)
            yield AudioWindow(clock(), np.zeros(15360, np.float32))

    monkeypatch.setattr("floodlight.io.audio_source.microphone", capture)
    result = CliRunner().invoke(app, ["mic-test"])
    assert result.exit_code == 1 and "Very quiet" in result.output

    def busy(*args, **kwargs):
        raise OSError("private device name")

    monkeypatch.setattr("floodlight.io.audio_source.microphone", busy)
    result = CliRunner().invoke(app, ["mic-test"])
    assert result.exit_code == 1 and "OSError" in result.output
    assert "private device name" not in result.output


def test_no_mic_incompatible_with_explicit_input():
    for option in (["--mic", "12"], ["--audio", "pyproject.toml"]):
        result = CliRunner().invoke(app, ["run", "--no-mic", *option])
        assert result.exit_code == 2 and "without" in result.output


def test_command_visible_before_speech(monkeypatch):
    from floodlight.io.audio_out import AudioOut, NullTTS

    replies = []
    assistant = Assistant(Settings(), Navigation(), None, True, False)
    assistant.display = replies.append
    assistant.say("An immediate response.")
    assert replies == ["An immediate response."]
    notice = assistant.replies.drain()[0]
    output = AudioOut(Settings().audio, NullTTS(), replies.append)
    output.start(notice, 100)
    assert replies == ["An immediate response."]
    output.close()


def test_keyboard_with_faulted_mic_and_busy_speaker(monkeypatch):
    import asyncio
    from unittest.mock import Mock

    from floodlight.app import DesktopPipeline, Inputs, Processors
    from floodlight.core.types import Severity
    from floodlight.io.replay import monotonic_ms

    def unavailable(stop, replay):
        raise OSError("device removed")

    def camera(stop, replay):
        stop.wait(2)
        return iter(())

    # INFO speech cannot be dispatched while the output has a warning.
    output = Mock(severity=Severity.WARNING, unavailable=False)
    settings = Settings()
    settings.runtime.restart_limit = 0
    worker = Assistant(settings, Navigation(), None, True, False)
    replies = []
    worker.display = replies.append
    monkeypatch.setattr("sys.stdin", io.StringIO("\nhelp\nstatus\n"))
    pipeline = DesktopPipeline(
        settings,
        Inputs(0, 12),
        Processors(lambda: None, None, lambda: None),
        output,
        monotonic_ms,
        camera,
        unavailable,
        assistant=worker,
    )
    asyncio.run(pipeline.run(0.6))
    assert pipeline._mic.status.fault
    assert not worker.mic_available
    assert any("Type a command" in text for text in replies)
    assert any("Maps offline" in text for text in replies)
    assert not worker.worker.is_alive()


def test_voice_rejects_discontinuous_audio_before_transcription(monkeypatch):
    assistant = Assistant(Settings(), Navigation(), None, True, False)
    assistant.cued.set()
    assistant.voice_cancel.clear()
    monkeypatch.setattr("floodlight.workers.assistant.monotonic_ms", lambda: 1000)

    def collect(seconds):
        for i in range(1, 10):
            assistant.audio.put(AudioWindow(1000 + 480 * i, np.ones(15360, np.float32), i // 5))
        return False

    monkeypatch.setattr(assistant.voice_cancel, "wait", collect)
    monkeypatch.setattr(
        "floodlight.workers.assistant.transcribe",
        lambda _: pytest.fail("Discontinuous command reached transcription"),
    )
    assert assistant._capture_voice() == ("", "Microphone interrupted. Type a command.")


def test_repeat_updates_navigation_instead_of_replaying_old_direction():
    from pathlib import Path

    from floodlight.core.types import Fix
    from floodlight.io.replay import monotonic_ms

    nav = Navigation(Path("examples/practice.json"), gps=Path("examples/practice.gpx"))
    assistant = Assistant(Settings(), nav, None, True, False)
    nav.fix = Fix(0, 0, 5, None, monotonic_ms())
    assistant._automatic()
    assistant.last = assistant.replies.drain()[0]
    assert assistant.navigation_reply_current(assistant.last)
    nav.failed = True
    assert not assistant.navigation_reply_current(assistant.last)
    assert assistant.handle("repeat") == "Location unavailable. Guidance paused."
    assistant.voice_cancel.clear()
    assert not assistant._voice_reply("repeat", "")
    pending = assistant.replies.drain()[0]
    assert assistant.navigation_reply_current(pending)
    nav.failed = False
    assert not assistant.navigation_reply_current(pending)
