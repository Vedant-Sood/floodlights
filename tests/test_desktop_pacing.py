import io
import sys
from types import SimpleNamespace

import numpy as np

from floodlight.config import Speech
from floodlight.io.audio_out import DesktopTTS
from floodlight.io.earcons import output_rate, synthesize


def test_direct_linux_speech(monkeypatch):
    args = []

    def start(argv, **kwargs):
        args.extend(argv)
        return SimpleNamespace(stdin=io.BytesIO())

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr("floodlight.io.audio_out.shutil.which", lambda name: "/usr/bin/espeak-ng")
    monkeypatch.setattr("floodlight.io.audio_out.subprocess.Popen", start)
    speech = DesktopTTS(Speech())
    speech.speak("private words")
    assert args[:3] == ["/usr/bin/espeak-ng", "-s", "150"]
    assert args[-1] == "--stdin" and "private" not in " ".join(args)
    assert 35000 < speech.info_timeout_ms("word " * 100) <= 120000


def test_native_speaker_timing(monkeypatch):
    monkeypatch.setitem(
        sys.modules,
        "sounddevice",
        SimpleNamespace(query_devices=lambda device, kind: dict(default_samplerate=48000)),
    )
    rate = output_rate(None)
    assert rate == 48000
    for name, wave in synthesize(rate).items():
        assert len(wave) == 2 * len(synthesize()[name])
        assert np.isfinite(wave).all()
