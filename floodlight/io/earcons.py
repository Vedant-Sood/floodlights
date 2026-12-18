"""Synthesize short stereo alerts from tones."""

import math

import numpy as np
from numpy.typing import NDArray

RATE = 24000

_PATTERNS = (
    ("critical", (880, 1320, 880, 1320, 880, 1320), 0.045, 0.02),
    ("warning", (660, 880), 0.075, 0.03),
    ("info", (520,), 0.12, 0.0),
    ("nav_turn", (440, 660), 0.09, 0.02),
    ("degraded", (530, 370, 280), 0.09, 0.025),
    ("ack", (620, 850), 0.06, 0.015),
    ("listening", (430, 610), 0.07, 0.015),
)


def synthesize() -> dict[str, NDArray[np.float32]]:
    """Return mono 24 kHz earcons with a click-free envelope."""
    result = {}
    for name, frequencies, duration, gap in _PATTERNS:
        t = np.arange(round(RATE * duration)) / RATE
        envelope = np.minimum(1, np.minimum(t, duration - t) / 0.008)
        silence = np.zeros(round(RATE * gap))
        segments = [
            np.concatenate((0.4 * envelope * np.sin(2 * np.pi * f * t), silence))
            for f in frequencies
        ]
        result[name] = np.concatenate(segments).astype(np.float32)
    return result


def stereo(samples: NDArray[np.float32], bearing_deg: float | None) -> NDArray[np.float32]:
    """Pan mono samples using the sine of camera-relative bearing."""
    position = math.sin(math.radians(bearing_deg)) if bearing_deg is not None else 0
    return np.column_stack(
        (samples * math.sqrt((1 - position) / 2), samples * math.sqrt((1 + position) / 2))
    ).astype(np.float32)
