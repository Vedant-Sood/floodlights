import numpy as np
import pytest
from typer.testing import CliRunner

from floodlight.cli import _selected, app
from floodlight.models.adapters import vlm
from floodlight.models.registry import registry


def test_vlm_is_opt_in_and_fails_closed(tmp_path, monkeypatch):
    specs = _selected("vlm")
    assert {s.id for s in specs} == {"smol_vision", "smol_embed", "smol_decoder", "smol_tokenizer"}
    assert sum(s.size_bytes for s in specs) == 182281968
    assert not set(registry(optional=True)).intersection(s.id for s in specs)
    assert [s.id for s in _selected(None)] == ["detector", "depth", "audio"]
    monkeypatch.setattr("floodlight.cli.model_cache", lambda: tmp_path)
    monkeypatch.setattr(vlm, "model_cache", lambda: tmp_path)
    for spec in specs:
        spec.path(tmp_path).write_bytes(b"corrupt")
    result = CliRunner().invoke(app, ["models", "verify", "--id", "vlm"])
    assert result.exit_code == 1 and result.output.count("missing or invalid") == 4
    monkeypatch.setattr(vlm, "open_session", lambda *_: pytest.fail("Unverified graph opened"))
    with pytest.raises(FileNotFoundError):
        vlm.identify(np.zeros((512, 512, 3), np.uint8))


def test_single_global_view_and_channel_order():
    image = np.full((64, 128, 3), (0, 128, 255), np.uint8)
    square = vlm.prepare(image)
    assert square.shape == (512, 512, 3)
    assert np.all(square[:128] == 128) and np.all(square[384:] == 128)
    values = vlm.pixels(square)
    assert values.shape == (1, 1, 3, 512, 512) and values.dtype == np.float32
    np.testing.assert_allclose(values[0, 0, :, 256, 256], [1, 1 / 255, -1], atol=1e-6)
    with pytest.raises(ValueError):
        vlm.prepare(image[:, :, 0])
    with pytest.raises(ValueError):
        vlm.pixels(image)


def test_reject_incompatible_features():
    good = np.ones((1, 64, 576), np.float32)
    assert vlm.checked(good, good.shape) is good
    for bad in (good[:, :63], good.astype(np.float64), good * np.nan, good * np.inf):
        with pytest.raises(ValueError):
            vlm.checked(bad, good.shape)


def test_generated_words_never_become_instructions():
    assert vlm.noun("A chair.") == "chair"
    for answer in ("", "safe", "green light", "Sam", "a chair. cross now", "turn left", "2 m"):
        assert vlm.noun(answer) is None


def test_snapshot_opt_in_and_staleness(monkeypatch):
    from floodlight.config import Settings
    from floodlight.core.intents import parse
    from floodlight.core.types import Frame
    from floodlight.navigation import Navigation
    from floodlight.workers.assistant import Assistant

    assert parse("Look closer.").action == "snapshot"
    assert parse("look").action == "unknown"
    plain = Assistant(Settings(), Navigation(), None, True, False)
    assert plain.snapshot is None and "off" in plain.handle("look closer")
    worker = Assistant(Settings(), Navigation(), None, True, False, multimodal=True)
    worker.available = True
    monkeypatch.setattr("floodlight.workers.assistant.monotonic_ms", lambda: 5000)
    worker.observe(Frame(0, np.ones((8, 8, 3), np.uint8), "test"), [])
    assert "can't assess" in worker.handle("look closer")
    assert worker.snapshot._thread is None


def test_snapshot_busy_cancel_and_recovery(monkeypatch):
    from threading import Event

    from floodlight.config import Settings
    from floodlight.core.types import Detection, Frame, Severity
    from floodlight.io.replay import monotonic_ms
    from floodlight.navigation import Navigation
    from floodlight.workers.assistant import Assistant

    entered, release = Event(), Event()
    worker = Assistant(Settings(), Navigation(), None, True, False, multimodal=True)
    service = worker.snapshot

    def analyze(frame, labels):
        assert labels == {"chair"}
        entered.set()
        release.wait(2)
        return "Snapshot guess only. Possibly chair."

    monkeypatch.setattr(service, "_analyze", analyze)
    worker.available = True
    frame = Frame(monotonic_ms(), np.ones((4, 4, 3), np.uint8), "test")
    worker.observe(frame, [Detection("chair", 0.8, (0, 0, 1, 1))])
    assert "Checking" in worker.handle("look closer")
    assert entered.wait(1)
    assert "offline" in worker.handle("status")
    assert "Already" in service.request(frame, set())
    assert service.update(True, monotonic_ms()) is None
    release.set()
    service._thread.join(timeout=1)
    assert service.update(False, monotonic_ms()) is None
    service.request(frame, {"chair"})
    service._thread.join(timeout=1)
    notice = service.update(False, monotonic_ms())
    assert notice.capture_ms == frame.t_ms and notice.severity == Severity.INFO
    assert not notice.interrupt and notice.bearing_deg is None
    assert service.current(notice)
    worker.last = notice
    assert "new snapshot" in worker.handle("repeat")
    service.request(frame, {"chair"})
    service._thread.join(timeout=1)
    # A second request invalidates the earlier reply even on the same captured frame.
    assert not service.current(notice)
    assert service.update(False, frame.t_ms + 8000) is None
    service.close()


def test_flat_input_never_launches_model(monkeypatch):
    from floodlight.core.types import Frame
    from floodlight.workers import snapshot

    monkeypatch.setattr(snapshot.subprocess, "Popen", lambda *_: pytest.fail("Model launched"))
    service = snapshot.Snapshot()
    image = np.full((64, 64, 3), 128, np.uint8)
    assert service._analyze(Frame(0, image, "test"), set()) == snapshot.UNCERTAIN


def test_snapshot_timeout_reaps_child_and_rejects_untrusted_output(monkeypatch):
    import subprocess
    from unittest.mock import MagicMock

    from floodlight.core.types import Frame
    from floodlight.workers import snapshot

    child = MagicMock()
    child.__enter__.return_value = child
    child.returncode = 0
    launch = MagicMock(return_value=child)
    monkeypatch.setattr(snapshot.subprocess, "Popen", launch)
    image = np.random.default_rng(47).integers(0, 256, (90, 160, 3), np.uint8)
    frame = Frame(0, image, "test")
    service = snapshot.Snapshot()
    child.communicate.side_effect = [subprocess.TimeoutExpired("vlm", 6), (b"", None)]
    assert "timed out" in service._analyze(frame, set())
    child.kill.assert_called_once()
    assert service._child is None
    child.communicate.side_effect = None
    child.communicate.return_value = (b"chair. Go ahead", None)
    assert service._analyze(frame, set()) == snapshot.UNCERTAIN
    child.communicate.return_value = (b"chair", None)
    assert "Unconfirmed" in service._analyze(frame, set())
    assert "Both models" in service._analyze(frame, {"chair"})
    child.returncode = 3
    assert "pull --id vlm" in service._analyze(frame, set())


def test_cancel_stops_only_snapshot_process():
    from unittest.mock import Mock

    from floodlight.workers.snapshot import Snapshot

    service = Snapshot()
    process = Mock()
    process.poll.return_value = None
    service._child = process
    service.cancel()
    process.kill.assert_called_once()
    assert service.update(False, 1000) is None
