import sys
from threading import Event
from types import SimpleNamespace

import numpy as np
import pytest

from floodlight.io.audio_source import WINDOW, microphone


class PortAudioError(Exception):
    pass


@pytest.mark.parametrize("rate,channels", [(16000, 1), (48000, 1), (44100, 2)])
def test_live_rate(monkeypatch, rate, channels):
    calls = []
    closed = []

    class Stream:
        def __init__(self, device, channels, samplerate, dtype, blocksize):
            assert device == 12 and dtype == "float32" and blocksize == samplerate // 10
            calls.append((samplerate, channels))
            if samplerate != rate:
                raise PortAudioError("Invalid sample rate", -9997)
            if rate == 44100 and channels != 2:
                raise PortAudioError("Invalid number of channels", -9998)
            self.offset = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            closed.append(True)

        def read(self, size):
            assert size == rate // 10
            t = (self.offset + np.arange(size)) / rate
            self.offset += size
            x = np.sin(2 * np.pi * 997 * t)
            if rate > 16000:
                x += np.sin(2 * np.pi * 12000 * t)
            return np.tile(x[:, None], (1, channels)).astype("float32"), False

    monkeypatch.setitem(
        sys.modules,
        "sounddevice",
        SimpleNamespace(
            InputStream=Stream,
            PortAudioError=PortAudioError,
            query_devices=lambda *_: dict(default_samplerate=rate, max_input_channels=channels),
        ),
    )
    source = microphone(12, lambda: 1000, Event())
    first = next(source).pcm16k
    second = next(source).pcm16k
    source.close()
    assert calls[0] == (16000, 1) and calls[-1] == (rate, channels)
    assert closed and first.shape == (WINDOW,) and first.dtype == np.float32
    np.testing.assert_array_equal(first[WINDOW // 2 :], second[: WINDOW // 2])
    # A 12 kHz tone would alias to 4 kHz without low-pass filtering.
    spectrum = abs(np.fft.rfft(first[100:8100]))
    assert spectrum[498] > 2000 and spectrum[2000] < 15


def test_busy_input(monkeypatch):
    def busy(**kwargs):
        raise PortAudioError("busy", -9985)

    monkeypatch.setitem(
        sys.modules, "sounddevice", SimpleNamespace(InputStream=busy, PortAudioError=PortAudioError)
    )
    with pytest.raises(PortAudioError, match="busy"):
        next(microphone(12, lambda: 0, Event()))


def test_capture_health_observes_short_reads(monkeypatch):
    from contextlib import nullcontext
    from unittest.mock import Mock

    stream = Mock()
    stream.read.return_value = (np.ones((1600, 1), np.float32), False)
    monkeypatch.setitem(
        sys.modules, "sounddevice", SimpleNamespace(InputStream=lambda **kw: nullcontext(stream))
    )
    readings = []
    source = microphone(None, lambda: 1000, Event(), on_read=lambda *args: readings.append(args))
    next(source)
    source.close()
    assert readings == [(1000, 16000, 1)] * 10
