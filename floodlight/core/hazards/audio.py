"""Temporal AudioSet hazard filtering and approach cues."""

import math
from collections import deque
from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from floodlight.core.types import Hazard, HazardKind, Severity

_GROUPS = (
    (HazardKind.HORN, ("vehicle horn", "car alarm", "truck horn", "honk")),
    (HazardKind.SIREN, ("siren", "ambulance", "fire truck", "emergency vehicle")),
    (HazardKind.ALARM, ("alarm", "smoke detector", "buzzer")),
    (HazardKind.SHOUT, ("shout", "yell", "scream")),
    (HazardKind.GLASS_BREAK, ("glass", "shatter")),
    (HazardKind.ENGINE_INTENSIFYING, ("engine", "motor vehicle")),
)


def loudness_db(pcm: NDArray[np.float32]) -> float:
    """Return RMS amplitude in dBFS, bounded below at -120 dBFS."""
    if not pcm.size:
        return -120
    return 20 * math.log10(max(1e-6, float(np.sqrt(np.square(pcm).mean()))))


class AudioHazards:
    def __init__(self, threshold: float, indoors: bool = False) -> None:
        self._threshold = threshold
        self._indoors = indoors
        self._windows: deque[tuple[int, dict[HazardKind, float], float]] = deque(maxlen=8)

    def reset(self) -> None:
        """Discard temporal evidence across a gap in microphone capture."""
        self._windows.clear()

    def evaluate(
        self, labels: Sequence[tuple[str, float]], pcm: NDArray[np.float32], t_ms: int
    ) -> list[Hazard]:
        """Classify sustained audio cues, using no bearing for mono microphones."""
        if self._windows and t_ms <= self._windows[-1][0]:
            return []
        if self._windows and t_ms - self._windows[-1][0] > 1000:
            self._windows.clear()
        scores: dict[HazardKind, float] = {}
        for label, score in labels:
            lower = label.casefold()
            for kind, patterns in _GROUPS:
                if any(pattern in lower for pattern in patterns):
                    scores[kind] = max(score, scores.get(kind, 0.0))
                    break
        level = loudness_db(pcm)
        self._windows.append((t_ms, scores, level))
        recent = list(self._windows)[-3:]
        hazards = []
        for kind, _ in _GROUPS:
            # Never re-stamp a past event as evidence in the current window.
            if scores.get(kind, 0.0) <= 0 or scores[kind] < self._threshold:
                continue
            hits = [window[kind] for _, window, _ in recent if window.get(kind, 0) > 0]
            qualifying = [score for score in hits if score >= self._threshold]
            strong_transient = kind == HazardKind.HORN and hits[-1] >= 0.8
            if len(qualifying) < 2 and not strong_transient:
                continue
            if kind == HazardKind.ENGINE_INTENSIFYING:
                past = next(
                    (db for stamp, _, db in reversed(self._windows) if t_ms - stamp >= 1900), None
                )
                if past is None or level - past <= 6:
                    continue
            severity = Severity.WARNING
            if kind == HazardKind.ALARM and self._indoors:
                severity = Severity.CRITICAL
            hazards.append(
                Hazard(kind, severity, None, None, None, max(qualifying), "audio", None, t_ms)
            )
        return hazards
