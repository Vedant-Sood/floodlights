from hypothesis import given
from hypothesis.strategies import integers

from floodlight.core.arbiter import AlertArbiter
from floodlight.core.phrasing import Phraser, clock_hour
from floodlight.core.types import Announcement, Hazard, HazardKind, Severity
from floodlight.io.earcons import stereo, synthesize
from floodlight.messages import messages


def notice(severity, key="car", expires=1000):
    return Announcement("Alert", severity, 0, None, key, severity == Severity.CRITICAL, expires)


def test_priority_expiry_and_preemption():
    queue = AlertArbiter()
    queue.submit(notice(Severity.INFO), 0)
    queue.submit(notice(Severity.WARNING, "old", 100), 1)
    queue.submit(notice(Severity.CRITICAL), 100)
    assert queue.pop(110, playing=Severity.INFO).severity == Severity.CRITICAL
    assert queue.pop(110, playing=Severity.CRITICAL) is None
    assert queue.pop(1000) is None


def test_cooldown_escalation_and_distance():
    arbiter = AlertArbiter()
    for stamp, severity, distance, expected in (
        (0, Severity.WARNING, 4, True),
        (10, Severity.WARNING, 3, False),
        (20, Severity.WARNING, 2, True),
        (30, Severity.CRITICAL, 2, True),
        (40, Severity.CRITICAL, 2, False),
        (2030, Severity.CRITICAL, 2, True),
    ):
        arbiter.submit(notice(severity, expires=3000), stamp, distance)
        assert bool(arbiter.pop(stamp)) == expected


@given(integers(-3600, 3600))
def test_clock_wrap(bearing):
    assert 1 <= clock_hour(bearing) <= 12
    assert clock_hour(bearing) == clock_hour(bearing + 360)


def test_critical_phrasing_and_pan():
    phraser = Phraser(messages())
    event = Hazard(
        HazardKind.VEHICLE_APPROACHING,
        Severity.CRITICAL,
        60,
        1.5,
        2,
        0.9,
        "vision",
        3,
        100,
        metric_distance=True,
    )
    assert phraser.announcement(event).text == "Stop. Vehicle, 2 o'clock, close."
    tone = stereo(synthesize()["critical"], 90)
    assert not tone[:, 0].any()
    assert tone[:, 1].any()


def test_output_cancels_speech_before_critical():
    from floodlight.config import Audio
    from floodlight.io.audio_out import AudioOut

    calls = []

    class SpeechProcess:
        def __init__(self, text):
            self.text = text
            self.killed = False

        def poll(self):
            return -9 if self.killed else None

        def kill(self):
            self.killed = True
            calls.append(("kill", self.text))

    class FakeTTS:
        def speak(self, text):
            calls.append(("play", text))
            return SpeechProcess(text)

    output = AudioOut(Audio(), FakeTTS(), lambda text: None)
    output.start(Announcement("Description", Severity.INFO, None, None, "info", False, 6000), 0)
    arbiter = AlertArbiter()
    critical = Announcement("Stop.", Severity.CRITICAL, 0, None, "critical", True, 2000)
    arbiter.submit(critical, 10)
    selected = arbiter.pop(12, output.severity)
    assert selected == critical
    output.start(selected, 12)
    assert calls == [("play", "Description"), ("kill", "Description"), ("play", "Stop.")]
    output.stop()


def test_approximate_distance_is_internal_metadata():
    hazard = Hazard(HazardKind.OBSTACLE, Severity.WARNING, -30, 2.2, None, 0.75, "vision", 5, 3000)
    notice = Phraser(messages(), directions="side").announcement(hazard)
    assert notice.text == "Obstacle, left."
    assert notice.capture_ms == 3000
    assert notice.distance_m == 2.2


def test_obsolete_health_notice_is_removed_without_discarding_hazards():
    arbiter = AlertArbiter()
    arbiter.submit(notice(Severity.WARNING, "health:camera"), 10)
    arbiter.submit(notice(Severity.CRITICAL, "vehicle"), 10)
    arbiter.cancel("health:camera")
    assert arbiter.pop(15).dedupe_key == "vehicle"
    assert arbiter.pop(15) is None


def test_device_removal_does_not_crash_dispatch_and_retries(monkeypatch):
    import sys
    from types import SimpleNamespace

    from floodlight.config import Audio
    from floodlight.io.audio_out import AudioOut, NullTTS

    class Removed(Exception):
        pass

    class Stream:
        def __init__(self, **kwargs):
            self.closed = False

        def start(self):
            pass

        @property
        def active(self):
            raise Removed()

        def abort(self):
            raise Removed()

        def close(self):
            self.closed = True

    monkeypatch.setitem(
        sys.modules,
        "sounddevice",
        SimpleNamespace(PortAudioError=Removed, OutputStream=Stream, CallbackStop=Exception),
    )
    events = []
    output = AudioOut(Audio(), NullTTS(), events.append)
    alert = Announcement("Horn.", Severity.WARNING, None, "warning", "horn", False, 9000)
    output.start(alert, 0)
    stream = output._stream
    output.tick(10)
    assert stream.closed
    assert output.unavailable
    output.start(alert, 5100)
    assert not output.unavailable
    output.stop()


def test_speech_start_error_does_not_disable_earcons(monkeypatch):
    from floodlight.config import Audio
    from floodlight.io.audio_out import AudioOut

    class Broken:
        def speak(self, text):
            raise OSError()

    events = []
    output = AudioOut(Audio(), Broken(), events.append)
    output.start(notice(Severity.INFO), 0)
    assert any("Speech output unavailable" in text for text in events)
    tones = []
    monkeypatch.setattr(output, "_start_earcon", tones.append)
    alert = Announcement("Horn.", Severity.WARNING, None, "warning", "horn", False, 9000)
    output.start(alert, 100)
    assert tones == [alert]


def test_incomplete_sounddevice_import_falls_back_to_text(monkeypatch):
    import sys
    from types import ModuleType

    from floodlight.config import Audio
    from floodlight.io.audio_out import AudioOut, NullTTS

    monkeypatch.setitem(sys.modules, "sounddevice", ModuleType("sounddevice"))
    events = []
    output = AudioOut(Audio(), NullTTS(), events.append)
    output.start(Announcement("Horn.", Severity.WARNING, None, "warning", "horn", False, 9000), 0)
    assert "Horn." in events
    assert output.unavailable


def test_shutdown_reaps_speech():
    from unittest.mock import Mock

    from floodlight.config import Audio
    from floodlight.io.audio_out import AudioOut

    tts = Mock()
    process = tts.speak.return_value
    process.poll.return_value = None
    output = AudioOut(Audio(), tts, lambda _: None)
    output.start(notice(Severity.INFO), 0)
    output.close()
    process.kill.assert_called_once()
    process.wait.assert_called_once_with(timeout=0.25)
