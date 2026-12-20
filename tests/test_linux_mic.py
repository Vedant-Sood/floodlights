"""Capture and recognition diagnostics without actual audio hardware."""

import io
import sys
from contextlib import nullcontext
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from typer.testing import CliRunner

from floodlight.cli import app
from floodlight.core.types import AudioWindow
from floodlight.io import linux_mic
from floodlight.io.audio_source import _downmix, microphone


def test_pipewire_reads_partial_blocks_without_portaudio(monkeypatch):
    process = Mock()
    process.stdout.fileno.return_value = 10
    process.poll.return_value = None
    launch = Mock(return_value=process)
    monkeypatch.setitem(sys.modules, "sounddevice", None)
    monkeypatch.setattr(linux_mic, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(linux_mic, "subprocess", SimpleNamespace(Popen=launch, DEVNULL=-3, PIPE=-1))
    pcm = np.tile(np.array([-16384, 16384], np.int16), 8000)
    raw = io.BytesIO(pcm.tobytes())
    fake_os = SimpleNamespace(read=lambda fd, size: raw.read(min(size, 501)))
    monkeypatch.setattr(linux_mic, "os", fake_os)
    monkeypatch.setattr(linux_mic, "select", SimpleNamespace(select=lambda *args: ([10], [], [])))
    reads = []
    source = microphone("pw-record", lambda: 123, Event(), on_read=lambda *a: reads.append(a))
    window = next(source)
    source.close()
    assert reads == [(123, 16000, 1)] * 10
    assert window.t_ms == 123
    np.testing.assert_array_equal(window.pcm16k, pcm[:15360] / 32768)
    assert "--raw" in launch.call_args.args[0]
    assert launch.call_args.args[0][-1] == "-"
    process.terminate.assert_called_once()
    process.wait.assert_called_once()
    process.stdout.close.assert_called_once()


def test_pipewire_eof_releases_process(monkeypatch):
    process = Mock()
    process.stdout.fileno.return_value = 11
    process.poll.return_value = 1
    monkeypatch.setattr(linux_mic, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(linux_mic.subprocess, "Popen", Mock(return_value=process))
    monkeypatch.setattr(linux_mic, "os", SimpleNamespace(read=lambda *_: b""))
    monkeypatch.setattr(linux_mic, "select", SimpleNamespace(select=lambda *args: ([11], [], [])))
    with pytest.raises(OSError, match="ended"):
        next(microphone("pw-record", lambda: 123, Event()))
    process.wait.assert_called_once()
    process.stdout.close.assert_called_once()


def test_native_rate_failure_stays_on_selected_input(monkeypatch):
    calls = []

    def open_stream(device, samplerate, **kwargs):
        calls.append((device, samplerate))
        if samplerate != 44100:
            raise RuntimeError("unsupported", -9997)
        stream = Mock()
        stream.read.return_value = (np.zeros((4410, 1), np.float32), False)
        return nullcontext(stream)

    sd = SimpleNamespace(
        InputStream=open_stream,
        PortAudioError=RuntimeError,
        query_devices=lambda *_: dict(default_samplerate=48000, max_input_channels=1),
    )
    monkeypatch.setitem(sys.modules, "sounddevice", sd)
    source = microphone(12, lambda: 1000, Event())
    next(source)
    source.close()
    assert calls == [(12, 48000), (12, 44100)]


def test_stereo_input_does_not_cancel_to_silence():
    wave = np.sin(np.arange(1600)).astype(np.float32)
    np.testing.assert_allclose(_downmix(np.column_stack((wave, -wave))), wave)
    np.testing.assert_allclose(_downmix(np.column_stack((wave, wave))), wave)
    with pytest.raises(OSError):
        _downmix(np.full((1600, 2), np.nan, np.float32))


@pytest.mark.parametrize("answer,code", [("Status.", 0), ("private phrase", 1)])
def test_mic_test_voice_is_read_only_and_private(monkeypatch, answer, code):
    def capture(device, clock, stop, *, on_read):
        assert device == "pw-record"
        for i in range(7):
            on_read(clock(), 16000, 1)
            yield AudioWindow(i * 480, np.sin(np.arange(15360)).astype(np.float32))

    def recognize(samples):
        assert samples.shape == (61440,)
        return answer

    monkeypatch.setattr("floodlight.cli.protect_offline_process", lambda: None)
    monkeypatch.setattr("floodlight.cli._report_models", lambda name: name == "voice")
    monkeypatch.setattr("floodlight.io.audio_source.microphone", capture)
    monkeypatch.setattr("floodlight.models.adapters.commands.transcribe", recognize)
    result = CliRunner().invoke(app, ["mic-test", "--mic", "pw-record", "--voice"])
    assert result.exit_code == code, result.output
    assert "private phrase" not in result.output
    assert "recognized" in result.output


def test_select_internal_source_with_headphones_connected(monkeypatch):
    import json

    def node(name, description, kind="Audio/Source"):
        return {
            "type": "PipeWire:Interface:Node",
            "info": {
                "props": {"node.name": name, "node.description": description, "media.class": kind}
            },
        }

    nodes = [
        node("bluez_input.headphones", "Headset Mono Microphone"),
        node("alsa_output.speaker", "Speaker", "Audio/Sink"),
        node("alsa_input.pci-dmic", "Raptor Lake Digital Microphone"),
    ]
    monkeypatch.setattr(linux_mic, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr("floodlight.cli.protect_offline_process", lambda: None)

    def dump(command, **kwargs):
        assert command == ["pw-dump"]
        return SimpleNamespace(stdout=json.dumps(nodes))

    monkeypatch.setattr(linux_mic.subprocess, "run", dump)
    result = CliRunner().invoke(app, ["mic-list"])
    assert result.exit_code == 0 and "pw-record:built-in" in result.output
    assert "speaker" not in result.output.lower()
    assert "--target=alsa_input.pci-dmic" in linux_mic.target_args("built-in")
    assert "--target=bluez_input.headphones" in linux_mic.target_args("bluez_input.headphones")
    nodes.append(node("alsa_input.pci-dmic2", "Second digital mic"))
    with pytest.raises(OSError):
        linux_mic.target_args("built-in")
    with pytest.raises(OSError):
        linux_mic.target_args("missing")
    assert linux_mic.target_args(None) == []


def test_named_source_is_forwarded_and_closed(monkeypatch):
    seen = []

    def capture(stop, target):
        seen.append(target)
        try:
            while True:
                yield np.ones(1600, np.float32)
        finally:
            seen.append("closed")

    monkeypatch.setattr(linux_mic, "pipewire_blocks", capture)
    source = microphone("pw-record:built-in", lambda: 1, Event())
    next(source)
    source.close()
    assert seen == ["built-in", "closed"]
