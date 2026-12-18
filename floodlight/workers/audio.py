"""Local audio-window classification."""

from collections.abc import Callable

from floodlight.core.hazards.audio import AudioHazards
from floodlight.core.types import AudioClassifier, AudioWindow, Hazard


class AudioWorker:
    def __init__(
        self,
        classifier: AudioClassifier,
        hazards: AudioHazards,
        *,
        fresh: Callable[[int], bool] | None = None,
    ) -> None:
        self._fresh = fresh
        self._classifier = classifier
        self._hazards = hazards

    def process(self, window: AudioWindow) -> list[Hazard]:
        """Run classification on a timestamped waveform and update event history."""
        labels = self._classifier(window.pcm16k, window.t_ms)
        if self._fresh is not None and not self._fresh(window.t_ms):
            return []
        return self._hazards.evaluate(labels, window.pcm16k, window.t_ms)
