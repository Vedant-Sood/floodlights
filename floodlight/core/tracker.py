"""Short-lived class-aware tracks with IoU association and Kalman prediction."""

from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

from floodlight.core.geometry import iou
from floodlight.core.types import Box, Detection, Track

Vector = NDArray[np.float64]


def _box(values: Vector) -> Box:
    return float(values[0]), float(values[1]), float(values[2]), float(values[3])


@dataclass
class _Filter:
    track: Track
    state: Vector
    covariance: Vector = field(default_factory=lambda: np.eye(8) * 0.02)
    predicted_ms: int = 0

    def predict(self, t_ms: int) -> None:
        dt = max(0, t_ms - self.predicted_ms) / 1000
        transition = np.eye(8)
        transition[:4, 4:] = np.eye(4) * dt
        self.state = transition @ self.state
        self.covariance = transition @ self.covariance @ transition.T + np.eye(8) * 0.001
        self.predicted_ms = t_ms

    def update(self, box: Box, t_ms: int) -> None:
        residual = np.asarray(box) - self.state[:4]
        noise = np.eye(4) * 0.003
        gain = np.linalg.solve(self.covariance[:4, :4] + noise, self.covariance[:4, :]).T
        self.state += gain @ residual
        self.covariance -= gain @ self.covariance[:4, :]
        self.track.box_xyxy = box
        self.track.history = [*self.track.history[-7:], (t_ms, box)]


class Tracker:
    def __init__(self) -> None:
        self._tracks: dict[int, _Filter] = {}
        self._next_id = 1

    def update(self, detections: list[Detection], t_ms: int) -> list[tuple[Track, Detection]]:
        """Associate detections and return confirmed tracks observed this frame."""
        self._tracks = {
            key: state
            for key, state in self._tracks.items()
            if t_ms - state.track.history[-1][0] <= 700
        }
        candidates: list[tuple[float, int, int]] = []
        for key, state in self._tracks.items():
            state.predict(t_ms)
            for index, detection in enumerate(detections):
                if state.track.label != detection.label:
                    continue
                overlap = max(
                    iou(_box(state.state), detection.box_xyxy),
                    iou(state.track.box_xyxy, detection.box_xyxy),
                )
                if overlap >= 0.25:
                    candidates.append((-overlap, key, index))
        matched_tracks: set[int] = set()
        matched_detections: set[int] = set()
        confirmed: list[tuple[Track, Detection]] = []
        for _, key, index in sorted(candidates):
            if key in matched_tracks or index in matched_detections:
                continue
            state = self._tracks[key]
            detection = detections[index]
            state.update(detection.box_xyxy, t_ms)
            matched_tracks.add(key)
            matched_detections.add(index)
            confirmed.append((state.track, detection))
        for index, detection in enumerate(detections):
            if index not in matched_detections:
                box = detection.box_xyxy
                track = Track(self._next_id, detection.label, box, [(t_ms, box)])
                self._tracks[self._next_id] = _Filter(
                    track, np.asarray([*box, 0, 0, 0, 0], dtype=np.float64), predicted_ms=t_ms
                )
                self._next_id += 1
        return confirmed
