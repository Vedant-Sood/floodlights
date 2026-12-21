import asyncio
from threading import Event

import numpy as np
import pytest

from floodlight.app import DesktopPipeline, Inputs, Processors
from floodlight.config import Settings
from floodlight.core.types import AudioWindow, Frame, Hazard, HazardKind, Severity
from floodlight.io.replay import monotonic_ms
from floodlight.workers.watchdog import Watchdog


class TestOutput:
    __test__ = False
    severity = None

    def __init__(self):
        self.events = []

    def start(self, notice, t_ms):
        self.events.append(notice)

    def stop(self):
        pass

    def tick(self, t_ms):
        pass


def test_bounded_pipeline_restart_with_explicit_test_adapters():
    hazard_processed = Event()

    def model(frame):
        hazard_processed.set()
        return [
            Hazard(
                HazardKind.OBSTACLE,
                Severity.CRITICAL,
                None,
                None,
                None,
                0.9,
                "vision",
                1,
                frame.t_ms,
            )
        ], ()

    def camera(stop, replay):
        image = np.random.default_rng(1).integers(40, 220, (64, 128, 3), dtype=np.uint8)
        yield Frame(monotonic_ms(), image, "test")

    def audio(stop, replay):
        yield AudioWindow(monotonic_ms(), np.ones(15360, dtype=np.float32) / 10)

    for _ in range(2):
        output = TestOutput()
        pipeline = DesktopPipeline(
            Settings(),
            Inputs(0, None),
            Processors(lambda: model, None, lambda: lambda _: []),
            output,
            monotonic_ms,
            camera,
            audio,
        )
        asyncio.run(pipeline.run(0.25))
        assert hazard_processed.is_set()
        assert output.events[0].dedupe_key == "first-run"
        assert "Keep using your primary mobility aid." in output.events[0].text
        assert any(event.text == "Stop. Obstacle." for event in output.events)
        assert pipeline.timings.summary()["counts"]["vision_inference_ms"] == 1


def test_stale_output_with_healthy_workers_and_recovery():
    from collections import deque

    from floodlight.io.trace import Stages

    now = 2000
    pipeline = DesktopPipeline(
        Settings(),
        Inputs(0, None),
        Processors(lambda: None, None, lambda: None),
        TestOutput(),
        lambda: now,
    )
    watchdog = Watchdog(0)
    watchdog.camera.observe(now)
    watchdog.microphone.observe(now)
    hazard = Hazard(HazardKind.OBSTACLE, Severity.CRITICAL, None, None, None, 0.9, "vision", 1, now)
    pipeline._vision_results.put((Stages(1300, 1300, 1310, 1950), []))
    pipeline._audio_results.put((Stages(1900, 1900, 1910, 1950), []))
    pipeline._submit_hazards(deque(), watchdog, now)
    assert pipeline._arbiter.pop(now) is None
    assert pipeline._issues(watchdog, now)["Vision model"].message_id == "stale"
    pipeline._vision_results.put((Stages(1900, 1900, 1910, 1950), [hazard]))
    pipeline._submit_hazards(deque(), watchdog, now)
    assert pipeline._arbiter.pop(now) is None
    assert pipeline._issues(watchdog, now)["Vision model"].message_id == "stale"
    pipeline._vision_results.put((Stages(1950, 1950, 1960, 1990), []))
    pipeline._submit_hazards(deque(), watchdog, now)
    assert not pipeline._issues(watchdog, now)
    watchdog.camera.observe(2600)
    watchdog.microphone.observe(2600)
    assert pipeline._issues(watchdog, 2600)["Vision model"].message_id == "stale"


def test_replay_does_not_claim_live_readiness():
    def camera(stop, replay):
        yield Frame(monotonic_ms(), np.ones((32, 32, 3), dtype=np.uint8), "replay")

    def audio(stop, replay):
        yield AudioWindow(monotonic_ms(), np.ones(15360, dtype=np.float32))

    from pathlib import Path

    output = TestOutput()
    pipeline = DesktopPipeline(
        Settings(),
        Inputs(Path("test.avi"), Path("test.wav")),
        Processors(lambda: lambda _: ([], ()), None, lambda: lambda _: []),
        output,
        monotonic_ms,
        camera,
        audio,
    )
    asyncio.run(pipeline.run(0.25))
    assert "replay" in output.events[0].text.lower()
    assert all(e.dedupe_key != "ready" for e in output.events)


def test_no_input_never_starts_models():
    calls = []

    def build():
        calls.append("loaded")
        return lambda _: []

    def empty(stop, replay):
        return ()

    pipeline = DesktopPipeline(
        Settings(),
        Inputs(0, None),
        Processors(build, build, build),
        TestOutput(),
        monotonic_ms,
        empty,
        empty,
    )
    asyncio.run(pipeline.run(0.1))
    assert not calls


def test_stalled_worker_blocks_next_pipeline_until_it_exits(monkeypatch):
    import floodlight.app as app

    entered = Event()
    release = Event()

    def blocked_camera(stop, replay):
        entered.set()
        release.wait()
        return iter(())

    monkeypatch.setattr(app, "_SHUTDOWN_TIMEOUT_S", 0.05)
    first = DesktopPipeline(
        Settings(),
        Inputs(0, None, no_mic=True),
        Processors(lambda: lambda _: ([], ()), None, lambda: lambda _: []),
        TestOutput(),
        monotonic_ms,
        blocked_camera,
    )
    second = _pipeline(TestOutput())
    try:
        asyncio.run(first.run(0.05))
        assert entered.is_set()
        assert first.timings.summary()["counts"]["shutdown_stalls"] == 1
        assert first._camera.thread is not None and first._camera.thread.is_alive()
        with pytest.raises(RuntimeError, match="previous pipeline worker"):
            asyncio.run(second.run(0.05))
        assert second._camera.thread is None
    finally:
        release.set()
        if first._camera.thread is not None:
            first._camera.thread.join(timeout=1)
    assert first._camera.thread is not None and not first._camera.thread.is_alive()
    asyncio.run(second.run(0.05))


def test_worker_is_tracked_when_later_startup_fails(monkeypatch):
    import floodlight.app as app

    entered = Event()
    release = Event()

    def blocked_camera(stop, replay):
        entered.set()
        release.wait()
        return iter(())

    def fail_launch(work):
        assert entered.wait(1)
        raise RuntimeError("launch failed")

    monkeypatch.setattr(app, "_SHUTDOWN_TIMEOUT_S", 0.05)
    first = DesktopPipeline(
        Settings(),
        Inputs(0, None, no_mic=True),
        Processors(lambda: lambda _: ([], ()), None, lambda: lambda _: []),
        TestOutput(),
        monotonic_ms,
        blocked_camera,
    )
    monkeypatch.setattr(first._vision, "launch", fail_launch)
    try:
        with pytest.raises(RuntimeError, match="launch failed"):
            asyncio.run(first.run(0.05))
        assert first.timings.summary()["counts"]["shutdown_stalls"] == 1
        with pytest.raises(RuntimeError, match="previous pipeline worker"):
            asyncio.run(_pipeline(TestOutput()).run(0.05))
    finally:
        release.set()
        if first._camera.thread is not None:
            first._camera.thread.join(timeout=1)


def test_late_model_results_cannot_confirm_next_observation():
    from floodlight.core.hazards.audio import AudioHazards
    from floodlight.core.hazards.vision import VisionHazards, VisionRules
    from floodlight.core.types import Detection
    from floodlight.workers.audio import AudioWorker
    from floodlight.workers.vision import VisionWorker

    vision = VisionWorker(
        lambda _: [Detection("chair", 0.9, (0.35, 0.3, 0.65, 0.95))],
        VisionHazards(VisionRules(), {}),
        fresh=lambda stamp: stamp > 0,
    )
    audio = AudioWorker(
        lambda *_: [("Siren", 0.9)], AudioHazards(0.35), fresh=lambda stamp: stamp > 0
    )
    for stamp in (0, 200, 400):
        alerts, _ = vision.process(Frame(stamp, np.ones((64, 64, 3), dtype=np.uint8), "test"))
        assert bool(alerts) == (stamp == 400)
        assert bool(audio.process(AudioWindow(stamp, np.ones(15360, dtype=np.float32)))) == (
            stamp == 400
        )


def test_replay_stall_does_not_blame_live_devices():
    from pathlib import Path

    pipeline = DesktopPipeline(
        Settings(),
        Inputs(Path("video.avi"), Path("audio.wav")),
        Processors(lambda: None, None, lambda: None),
        TestOutput(),
        monotonic_ms,
    )
    issues = pipeline._issues(Watchdog(0), 2000)
    assert issues["camera"].message_id == "video_replay_lost"
    assert issues["microphone"].message_id == "audio_replay_lost"


def test_recent_reads_do_not_hide_stale_model_or_muted_input():
    pipeline = DesktopPipeline(
        Settings(),
        Inputs(0, None),
        Processors(lambda: None, None, lambda: None),
        TestOutput(),
        monotonic_ms,
    )
    watchdog = Watchdog(0)
    watchdog.microphone.observe(1000)
    pipeline._read_block(1900, 48000, 1)
    issues = pipeline._issues(watchdog, 2000)
    assert "microphone" not in issues
    assert issues["Audio model"].message_id == "stale"
    assert pipeline._issues(watchdog, 2401)["microphone"].message_id == "mic_lost"
    watchdog.microphone.observe(2500, "mic_quiet")
    pipeline._read_block(7500, 48000, 1)
    assert pipeline._issues(watchdog, 7500)["microphone"].message_id == "mic_quiet"
    watchdog.microphone.observe(7600)
    assert "microphone" not in pipeline._issues(watchdog, 7600)


def test_no_mic_skips_capture_and_classification():
    output = TestOutput()
    pipeline = DesktopPipeline(
        Settings(),
        Inputs(0, None, no_mic=True),
        Processors(lambda: None, None, lambda: None),
        output,
        monotonic_ms,
        lambda *_: iter(()),
    )
    asyncio.run(pipeline.run(0.1))
    assert pipeline._mic.thread is None and pipeline._sound.thread is None
    assert "Microphone disabled" in output.events[0].text
    assert all("Floodlight ready" not in event.text for event in output.events)


def _pipeline(output, assistant=None, depth=None):
    return DesktopPipeline(
        Settings(),
        Inputs(0, None),
        Processors(lambda: lambda _: ([], ()), depth, lambda: lambda _: []),
        output,
        monotonic_ms,
        lambda stop, replay: iter(()),
        lambda stop, replay: iter(()),
        assistant=assistant,
    )


def test_depth_resumes_after_throttling_without_false_stall():
    pipeline = _pipeline(TestOutput(), depth=lambda: lambda frame, boxes: [])
    watchdog = Watchdog(0)
    pipeline._freshness["depth"].accept(900, 1000)
    pipeline._set_throttle(3, 1000)
    watchdog.camera.observe(60000)
    assert pipeline._issues(watchdog, 60000)["throttle"].message_id == "terrain_disabled"
    pipeline._set_throttle(2, 60000)
    issues = pipeline._issues(watchdog, 60100)
    assert issues["throttle"].message_id == "terrain_disabled"
    assert "Depth model" not in issues
    watchdog.camera.observe(61200)
    assert pipeline._issues(watchdog, 61200)["Depth model"].message_id == "stale"


def test_location_loss_notice_survives_other_speech():
    from pathlib import Path

    from floodlight.core.types import Fix
    from floodlight.navigation import Navigation
    from floodlight.workers.assistant import Assistant

    class BusyOutput(TestOutput):
        """Play another reply for the first 150 ms."""

        def __init__(self):
            super().__init__()
            self.until = monotonic_ms() + 150

        @property
        def severity(self):
            return Severity.INFO if monotonic_ms() < self.until else None

    nav = Navigation(Path("examples/practice.json"), gps=Path("examples/practice.gpx"))
    assistant = Assistant(Settings(), nav, None, False, False)
    assistant.start = lambda: ""
    assistant.close = lambda: None
    nav.fix = Fix(0, 0, 5, None, monotonic_ms() - 6000)
    assistant._automatic()
    output = BusyOutput()
    asyncio.run(_pipeline(output, assistant).run(0.4))
    texts = [event.text for event in output.events]
    assert texts.count("Location lost. Guidance paused.") == 1


def test_navigation_rechecks_location_before_dispatch():
    from pathlib import Path

    from floodlight.core.types import Fix
    from floodlight.navigation import Navigation
    from floodlight.workers.assistant import Assistant

    for recovered in (True, False):
        nav = Navigation(Path("examples/practice.json"), gps=Path("examples/practice.gpx"))
        assistant = Assistant(Settings(), nav, None, False, False)
        assistant.start = lambda: ""
        assistant.close = lambda: None
        nav.fix = Fix(0.00032, 0, 5, None, monotonic_ms() - 3000)
        assistant._automatic()
        assistant.replies.drain()
        nav.fix = Fix(0.00056, 0, 5, None, monotonic_ms())
        nav.failed = recovered
        assistant._automatic()
        if not recovered:
            assert "right" in nav.next_turn()
            assistant.voice_cancel.clear()
            assistant.mic_available = True
            assert not assistant._voice_reply("next turn", "")
        pending = assistant.replies.drain()
        assert len(pending) == (1 if recovered else 2)
        for reply in pending:
            assert assistant.navigation_reply_current(reply)
            assistant.replies.put(reply)
        # A fix arrives or fails while replies are still in the worker's buffer.
        nav.failed = not recovered
        output = TestOutput()
        asyncio.run(_pipeline(output, assistant).run(0.15))
        assert not any("right" in n.text or "Location lost" in n.text for n in output.events)
        assert assistant.last is None


def test_depth_recovery_requires_post_resume_capture():
    from collections import deque

    from floodlight.io.trace import Stages

    pipeline = _pipeline(TestOutput(), depth=lambda: lambda frame, boxes: [])
    watchdog = Watchdog(0)

    def events(now):
        watchdog.camera.observe(now)
        watchdog.microphone.observe(now)
        for stream in ("vision", "audio"):
            pipeline._freshness[stream].accept(now, now)
        return [
            e.message_id for e in pipeline._health.evaluate(pipeline._issues(watchdog, now), now)
        ]

    pipeline._set_throttle(3, 1000)
    assert events(59000) == ["terrain_disabled"]
    pipeline._set_throttle(2, 60000)
    assert not events(60100)
    # Even an in-budget result from before resumption cannot confirm recovery.
    pipeline._terrain_results.put((Stages(59999, 59999, 60001, 60150), []))
    pipeline._submit_hazards(deque(), watchdog, 60200)
    assert not events(60200)
    assert events(61200) == ["stale"]
    pipeline._terrain_results.put((Stages(61210, 61220, 61230, 61240), []))
    pipeline._submit_hazards(deque(), watchdog, 61300)
    assert events(61300) == ["resumed"]
    assert not events(61400)


def test_location_recovery_during_tick_cannot_relabel_loss_as_a_turn(monkeypatch):
    from pathlib import Path

    from floodlight.core.types import Fix
    from floodlight.navigation import Navigation
    from floodlight.workers.assistant import Assistant

    nav = Navigation(Path("examples/practice.json"), gps=Path("examples/practice.gpx"))
    nav.fix = Fix(0, 0, 5, None, monotonic_ms() - 6000)
    tick = nav.tick

    def recover():
        messages = tick()
        nav.fix = Fix(0, 0, 5, None, monotonic_ms())
        return messages

    monkeypatch.setattr(nav, "tick", recover)
    assistant = Assistant(Settings(), nav, None, False, False)
    assistant._automatic()
    pending = assistant.replies.drain()[0]
    assert pending.text == "Location lost. Guidance paused."
    assert not assistant.navigation_reply_current(pending)
