import asyncio
from threading import Event

import numpy as np

from floodlight.app import DesktopPipeline, Inputs, Processors
from floodlight.config import Settings
from floodlight.core.types import AudioWindow, Frame, Hazard, HazardKind, Severity
from floodlight.io.replay import monotonic_ms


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
        assert any(event.text == "Stop. Obstacle." for event in output.events)
        assert pipeline.timings.summary()["counts"]["vision_inference_ms"] == 1
