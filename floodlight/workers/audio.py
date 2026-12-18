"""Local audio-window classification."""

from floodlight.core.hazards.audio import AudioHazards
from floodlight.core.types import AudioClassifier, AudioWindow, Hazard


class AudioWorker:
    def __init__(self, classifier: AudioClassifier, hazards: AudioHazards) -> None:
        self._classifier = classifier
        self._hazards = hazards

    def process(self, window: AudioWindow) -> list[Hazard]:
        """Run classification on a timestamped waveform and update event history."""
        labels = self._classifier(window.pcm16k, window.t_ms)
        return self._hazards.evaluate(labels, window.pcm16k, window.t_ms)
