import shutil
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from cryptography.fernet import InvalidToken

from floodlight.config import Settings
from floodlight.core.arbiter import AlertArbiter
from floodlight.core.intents import Command, Confirmation, parse
from floodlight.core.people import match
from floodlight.core.types import Announcement, Detection, Frame, Severity
from floodlight.io.replay import monotonic_ms
from floodlight.models.adapters.commands import read_text, transcribe
from floodlight.models.registry import registry
from floodlight.navigation import Navigation
from floodlight.storage.face_store import FaceStore
from floodlight.workers.assistant import Assistant


def test_command_corpus():
    # Expected actions are independent of the implementation's lookup table.
    corpus = {
        "ahead": "ahead|what's ahead|what is ahead|whats ahead?|what is in front of me",
        "describe": "describe|describe the scene|describe my surroundings|scene|what do you see",
        "snapshot": "look closer|check snapshot|analyze snapshot",
        "read": "read|read this|read text|read the text|read it|what does this say",
        "who": "who|whó is here|who's here|who is nearby|who is there|who do you see",
        "where": "where am I|where are we|location|current location|my location",
        "next": "next turn|next instruction|next step|next|what's next",
        "repeat": "repeat|say that again|repeat that|again|repeat last message",
        "cancel": "cancel|cancel speech|stop talking|stop speaking|never mind|cancel that",
        "stop_nav": "stop navigation|cancel navigation|stop route|end route|stop navigating",
        "louder": "louder|speak louder|volume up|turn it up|increase volume",
        "quieter": "quieter|speak quieter|volume down|turn it down|decrease volume",
        "faster": "faster|speak faster|speed up|talk faster|increase speed",
        "slower": "slower|speak slower|slow down|talk slower|decrease speed",
        "low": "less detail|less details|brief mode|short answers",
        "normal": "normal detail|normal mode|normal answers",
        "high": "more detail|more details|detailed mode|long answers",
        "quiet": "quiet mode|mute info|quiet|less speech",
        "unmute": "unmute|resume speech|quiet mode off",
        "help": "help|help me|commands|what can I say|list commands|please help",
        "more_help": "more help|all commands|more commands",
        "status": "status|system status|health|check status|how are my sensors|statuz",
        "listen": "listen|push to talk",
        "quit": "quit|exit|shut down",
        "unknown": "|dance|confrm|emergncy|forget|cross now|do not confirm",
        "confirm": "confirm",
        "emergency": "emergency",
    }
    cases = [
        (utterance, expected)
        for expected, phrases in corpus.items()
        for utterance in phrases.split("|")
    ]
    assert len(set(cases)) >= 100
    for phrase, expected in cases:
        assert parse(phrase).action == expected, phrase
    assert parse("Remember this person as José") == Command("enroll", "José")
    assert parse("forget José") == Command("forget", "José")
    assert parse("Take me to Oak Road") == Command("navigate", "Oak Road")


def test_voice_features_decode_and_invalid(monkeypatch):
    class Encoder:
        def run(self, _, inputs):
            mel = inputs["input_features"]
            assert mel.shape == (1, 80, 3000)
            assert mel.dtype == np.float32 and np.isfinite(mel).all()
            return [np.zeros((1, 1500, 384), np.float32)]

    def run(_, inputs):
        ids = inputs["input_ids"][0]
        assert ids[:2].tolist() == [50257, 50362]
        logits = np.zeros((1, len(ids), 51864), np.float32)
        logits[0, -1, 100 if len(ids) == 2 else 50256] = 1
        return [logits]

    model = SimpleNamespace(run=run)
    monkeypatch.setattr(
        "floodlight.models.adapters.commands.optional_session",
        lambda key: Encoder() if key == "voice" else model,
    )
    monkeypatch.setattr("floodlight.models.adapters.commands._vocab", lambda: {100: b" Help"})
    wave = np.sin(np.arange(16000, dtype=np.float32))
    assert transcribe(wave) == "Help"
    assert not transcribe(np.zeros_like(wave))
    with pytest.raises(ValueError):
        transcribe(np.full(16000, np.nan, dtype=np.float32))
    model.run = lambda *_: [np.zeros((1, 50, 31))]
    with pytest.raises(ValueError):
        transcribe(wave)


def test_opt_in_only():
    assert not Settings().people.enabled
    optional = registry(optional=True)
    expected = {"voice", "decoder", "vocab", "yunet", "sface", "tiny"}
    assert set(optional) - set(registry()) == expected
    assert sum(s.size_bytes for s in optional.values()) < 300000000


def test_consent_and_encrypted_store(tmp_path):
    prompt = Confirmation()
    assert prompt.take(0) is None
    cmd = Command("enroll", "Sam")
    assert "consent" in prompt.request(cmd, 0)
    assert prompt.take(20001) is None
    prompt.request(cmd, 30000)
    assert prompt.take(31000) == cmd
    assert prompt.take(31001) is None
    path = tmp_path / "templates"
    secret = "a test passphrase"
    store = FaceStore(path, secret)
    a, b = np.eye(128, dtype=np.float32)[:2]
    with pytest.raises(ValueError):
        store.enroll("Synthetic", [a] * 5, consent=False)
    assert not path.exists()
    store.enroll("Synthetic", [a] * 5, consent=True)
    assert b"Synthetic" not in path.read_bytes()
    with pytest.raises(InvalidToken):
        FaceStore(path, "wrong passphrase")
    loaded = FaceStore(path, secret)
    assert match(a, loaded.people) == "Synthetic"
    assert match(b, loaded.people) is None
    loaded.enroll("Other", [a] * 5, consent=True)
    assert match(a, loaded.people) is None
    assert loaded.forget("other")
    assert loaded.forget("everyone")
    assert not FaceStore(path, secret).people
    with pytest.raises(ValueError):
        store.forget("Synthetic")


def test_router_uncertainty_and_controls():
    worker = Assistant(Settings(), Navigation(), None, True, False)
    assert "disabled" in worker.handle("who")
    assert "assess" in worker.handle("describe")
    worker.available = True
    image = np.zeros((24, 32, 3), np.uint8)
    worker.observe(Frame(monotonic_ms() - 2000, image, "fake"), [])
    assert "assess" in worker.handle("ahead")
    worker.observe(Frame(monotonic_ms(), image, "fake"), [])
    assert "Hazards may still" in worker.handle("ahead")
    worker.observe(
        Frame(monotonic_ms(), image, "fake"),
        [
            Detection("traffic light", 0.9, (0.3, 0.1, 0.7, 0.8)),
            Detection("chair", 0.9, (0.4, 0.4, 0.6, 0.8)),
        ],
    )
    assert worker.handle("ahead") == "Possible objects. chair ahead. Distance uncertain."
    assert "confirm" in worker.handle("emergency").lower()
    worker.handle("cancel")
    assert worker.handle("confirm") == "Nothing pending."
    worker.handle("faster")
    assert worker.settings.speech.rate_wpm == 170
    worker.handle("slower")
    assert worker.settings.speech.rate_wpm == 150
    worker.handle("quiet mode")
    assert worker.muted_until > monotonic_ms()
    queue = AlertArbiter()
    alert = Announcement("Warning", Severity.WARNING, None, None, "hazard", False, 900)
    queue.submit(alert, 0)
    assert queue.pop(1, Severity.INFO) == alert


@pytest.mark.skipif(not shutil.which("tesseract"), reason="System Tesseract unavailable")
def test_generated_text():
    image = np.full((240, 800, 3), 255, np.uint8)
    cv2.putText(image, "PLATFORM 12", (90, 145), cv2.FONT_HERSHEY_SIMPLEX, 2.5, (0, 0, 0), 5)
    assert read_text(image) == "PLATFORM 12"


def test_voice_window_routing_and_confirmation_boundary(monkeypatch):
    from floodlight.core.types import AudioWindow
    from floodlight.workers import assistant

    worker = Assistant(Settings(), Navigation(), None, True, False)
    monkeypatch.setattr(assistant, "monotonic_ms", lambda: 1000)
    monkeypatch.setattr(worker.cued, "wait", lambda _: True)

    def capture(seconds):
        assert worker.listening
        for i in range(1, 10):
            pcm = np.full(15360, i, np.float32)
            worker.audio.put(AudioWindow(1000 + 480 * i, pcm))
        return False

    monkeypatch.setattr(worker.voice_cancel, "wait", capture)

    def recognize(pcm):
        assert pcm[::7680].tolist() == list(range(1, 10))
        return "status"

    monkeypatch.setattr(assistant, "transcribe", recognize)
    assert not worker.handle("listen")
    worker.voice.join(timeout=2)
    assert not worker._voice_reply(*worker.spoken.drain()[0])
    notices = worker.replies.drain()
    assert notices[0].earcon == "listening"
    assert notices[1].earcon == "ack" and "offline" in notices[1].text
    monkeypatch.setattr(assistant, "transcribe", lambda _: "confirm")
    assert not worker.handle("listen")
    worker.voice.join(timeout=2)
    assert "keyboard" in worker._voice_reply(*worker.spoken.drain()[0])
    assert not worker.listening


def test_no_plaintext_or_insecure_keyring(monkeypatch, tmp_path):
    from floodlight.storage import face_store

    monkeypatch.setattr(face_store, "user_data_path", lambda _: tmp_path)
    monkeypatch.setattr(face_store.keyring, "get_keyring", lambda: object())
    with pytest.raises(RuntimeError):
        face_store.unlock(False)
    assert not list(tmp_path.iterdir())


def test_tts_does_not_include_text_in_process_arguments(monkeypatch):
    import io

    from floodlight.io.audio_out import DesktopTTS

    args = []

    def child(argv, **kwargs):
        args.extend(argv)
        return SimpleNamespace(stdin=io.BytesIO())

    monkeypatch.setattr("floodlight.io.audio_out.subprocess.Popen", child)
    DesktopTTS(Settings().speech).speak("private example")
    assert "private example" not in " ".join(args)


def test_enrollment_requires_consistent_separated_samples(monkeypatch):
    from floodlight.workers import assistant

    vector = np.eye(128, dtype=np.float32)[0]

    def frames():
        for i in range(5):
            yield Frame(i * 750, np.full((30, 30, 3), i, dtype=np.uint8), "test")

    stop = SimpleNamespace(wait=lambda _: False)
    monkeypatch.setattr(assistant, "faces", lambda _: [vector])
    assert len(assistant.collect(iter(frames()).__next__, stop)) == 5
    monkeypatch.setattr(assistant, "faces", lambda _: [vector, vector])
    assert not assistant.collect(iter(frames()).__next__, stop)


def test_short_mel_matches_full_padded_context():
    from floodlight.models.adapters.commands import _filters, log_mel

    pcm = np.random.default_rng(3).standard_normal(63327).astype(np.float32)
    padded = np.pad(np.pad(pcm, (0, 480000 - len(pcm))), 200, mode="reflect")
    frames = np.lib.stride_tricks.sliding_window_view(padded, 400)[::160][:-1]
    power = (abs(np.fft.rfft(frames * np.hanning(401)[:-1], axis=1)) ** 2).astype(np.float32)
    log = np.log10(np.maximum(_filters() @ power.T, 1e-10))
    expected = (np.maximum(log, log.max() - 8) + 4) / 4
    np.testing.assert_allclose(log_mel(pcm)[0], expected, rtol=1e-5, atol=1e-6)


def test_partial_first_hop_preserves_command_start(monkeypatch):
    from floodlight.core.types import AudioWindow
    from floodlight.workers import assistant

    worker = Assistant(Settings(), Navigation(), None, True, False)
    monkeypatch.setattr(assistant, "monotonic_ms", lambda: 1000)
    monkeypatch.setattr(worker.cued, "wait", lambda _: True)

    def capture(seconds):
        for i in range(9):
            pcm = np.zeros(15360, np.float32)
            if not i:
                pcm[:-3200] = -1
                pcm[-3200:] = 1
            worker.audio.put(AudioWindow(1200 + 480 * i, pcm))
        return False

    def recognize(pcm):
        assert np.all(pcm[:3200] == 1) and np.all(pcm[3200:] == 0)
        return "help"

    monkeypatch.setattr(worker.voice_cancel, "wait", capture)
    monkeypatch.setattr(assistant, "transcribe", recognize)
    assert not worker.handle("listen")
    worker.voice.join(timeout=2)
    assert not worker._voice_reply(*worker.spoken.drain()[0])


@pytest.mark.parametrize("spoken,index", [("One.", "1"), (" 2. ", "2"), ("THREE!", "3")])
def test_voice_destination_choice_with_punctuation(monkeypatch, spoken, index):
    from floodlight.core.types import AudioWindow
    from floodlight.workers import assistant

    worker = Assistant(Settings(), Navigation(), None, True, False)
    monkeypatch.setattr(assistant, "monotonic_ms", lambda: 1000)
    monkeypatch.setattr(worker.cued, "wait", lambda _: True)

    def capture(seconds):
        for i in range(1, 10):
            worker.audio.put(AudioWindow(1000 + 480 * i, np.zeros(15360, np.float32)))
        return False

    requests = []

    async def request(action, argument=""):
        requests.append((action, argument))
        return "Route ready."

    monkeypatch.setattr(worker.voice_cancel, "wait", capture)
    monkeypatch.setattr(worker.nav, "request", request)
    monkeypatch.setattr(assistant, "transcribe", lambda _: spoken)
    assert not worker.handle("listen")
    worker.voice.join(timeout=2)
    assert not worker._voice_reply(*worker.spoken.drain()[0])
    assert requests == [("choose", index)]
    assert worker.replies.drain()[-1].text == "Route ready."
