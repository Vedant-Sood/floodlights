"""Rules for collision, vehicle, obstacle, and signal alerts."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise

import numpy as np
from numpy.typing import NDArray

from floodlight.core.calibration import CameraCalibration, estimate_distance
from floodlight.core.geometry import bearing, in_corridor
from floodlight.core.types import Box, Detection, Frame, Hazard, HazardKind, Severity, Track

VEHICLES = frozenset({"bicycle", "car", "motorcycle", "bus", "truck", "train"})
ANIMALS = frozenset({"dog", "horse", "cow"})


@dataclass(frozen=True)
class VisionRules:
    hfov_deg: float = 70
    camera_height_m: float = 1.2
    pitch_deg: float = 0
    corridor_near: float = 0.5
    corridor_far: float = 0.2
    ttc_critical_s: float = 3
    ttc_warning_s: float = 6


def collision_time_s(history: Sequence[tuple[int, Box]]) -> float | None:
    """Estimate TTC in seconds by fitting box height over at least four samples."""
    if len(history) < 4:
        return None
    times = np.asarray([(t_ms - history[-1][0]) / 1000 for t_ms, _ in history])
    heights = np.asarray([box[3] - box[1] for _, box in history])
    elapsed = times[-1] - times[0]
    if elapsed <= 0 or heights[-1] <= heights[0] * 1.03:
        return None
    centered = times - times.mean()
    slope = float(np.dot(centered, heights - heights.mean()) / np.dot(centered, centered))
    return float(heights[-1] / slope) if slope > 0 else None


def signal_color(hsv: NDArray[np.uint8]) -> str:
    """Classify a cropped HSV traffic-light candidate."""
    if hsv.size == 0:
        return "unknown"
    hue, saturation, value = hsv.transpose(2, 0, 1)
    lit = (saturation > 105) & (value > 130)
    red = int(np.count_nonzero(lit & ((hue < 12) | (hue > 167))))
    green = int(np.count_nonzero(lit & (hue >= 40) & (hue <= 95)))
    minimum = max(3, hue.size // 25)
    if red >= minimum and red > 2 * green:
        return "red"
    if green >= minimum and green > 2 * red:
        return "green"
    return "unknown"


def closing_course(
    history: Sequence[tuple[int, Box]], rules: VisionRules, *, camera_stable: bool
) -> float | None:
    """Estimate apparent TTC only for persistent tracks likely to enter the corridor."""
    if not camera_stable or len(history) < 4:
        return None
    recent = history[-5:]
    elapsed_s = (recent[-1][0] - recent[0][0]) / 1000
    if elapsed_s < 0.18 or any(newer[0] - older[0] > 350 for older, newer in pairwise(recent)):
        return None
    ttc = collision_time_s(recent)
    if ttc is None:
        return None
    widths = [box[2] - box[0] for _, box in recent]
    heights = [box[3] - box[1] for _, box in recent]
    if widths[0] <= 0 or heights[0] <= 0 or widths[-1] / widths[0] < 1.05:
        return None
    ratios = [width / max(height, 1e-4) for width, height in zip(widths, heights, strict=True)]
    if max(ratios) > 1.45 * min(ratios):
        return None
    start, end = recent[0][1], recent[-1][1]
    x0, x1 = (start[0] + start[2]) / 2, (end[0] + end[2]) / 2
    projected = x1 + (x1 - x0) / elapsed_s * min(ttc, 1.3)
    if abs(bearing(x1, rules.hfov_deg) - bearing(x0, rules.hfov_deg)) > 12:
        return None
    if not in_corridor(projected, max(end[3], 0.57), rules.corridor_near, rules.corridor_far):
        return None
    return ttc


def persistent_obstruction(track: Track, rules: VisionRules) -> bool:
    """Require sustained large center coverage without inferring pose or range."""
    history = track.history
    if len(history) < 4 or history[-1][0] - history[0][0] < 300:
        return False
    if any(not 0 < b[0] - a[0] <= 350 for a, b in pairwise(history)):
        return False
    return all(
        x1 <= 0.5 <= x2
        and x2 - x1 >= 0.18
        and y2 >= 0.72
        and y2 - y1 >= 0.23
        and in_corridor((x1 + x2) / 2, y2, rules.corridor_near, rules.corridor_far)
        for _, (x1, y1, x2, y2) in history
    )


class VisionHazards:
    def __init__(self, rules: VisionRules, heights: Mapping[str, tuple[float, float]]) -> None:
        self._rules = rules
        self._heights = heights

    def evaluate(
        self,
        frame: Frame,
        tracks: Sequence[tuple[Track, Detection]],
        calibration: CameraCalibration | None = None,
        *,
        camera_stable: bool = False,
    ) -> list[Hazard]:
        """Evaluate fresh confirmed tracks without interpreting crossing signals."""
        results: list[Hazard] = []
        height, width = frame.image.shape[:2]
        if calibration is None:
            calibration = CameraCalibration.approximate(
                width,
                height,
                self._rules.hfov_deg,
                self._rules.camera_height_m,
                self._rules.pitch_deg,
                frame.camera_id,
            )
        for track, detection in tracks:
            hazard = self._evaluate(frame, track, detection, calibration, camera_stable)
            if hazard is not None:
                results.append(hazard)
        return results

    def _evaluate(
        self,
        frame: Frame,
        track: Track,
        detection: Detection,
        calibration: CameraCalibration,
        camera_stable: bool,
    ) -> Hazard | None:
        if track.label == "traffic light":
            return None
        rules = self._rules
        box = detection.box_xyxy
        center_x = (box[0] + box[2]) / 2
        direction = calibration.bearing_deg(center_x)
        estimate = estimate_distance(
            box, calibration, self._heights.get(track.label), frame.t_ms, stable=camera_stable
        )
        dist, low = estimate.distance_m, estimate.lower_m
        ttc = closing_course(track.history, rules, camera_stable=camera_stable)
        corridor = in_corridor(center_x, box[3], rules.corridor_near, rules.corridor_far)
        kind = HazardKind.OBSTACLE
        severity = Severity.WARNING
        if (
            track.label in VEHICLES
            and ttc is not None
            and (abs(direction) <= 45 and ttc < rules.ttc_critical_s)
        ):
            kind, severity = HazardKind.VEHICLE_APPROACHING, Severity.CRITICAL
        elif track.label in VEHICLES and (
            (low is not None and low < 4)
            or (corridor and ttc is not None and ttc < rules.ttc_warning_s)
        ):
            kind = HazardKind.VEHICLE_NEAR
            if corridor and low is not None and low < 1.2:
                severity = Severity.CRITICAL
        elif track.label == "person" and corridor and ttc is not None and ttc < 2.5:
            kind = HazardKind.PERSON_COLLISION
        elif (
            track.label != "person"
            and corridor
            and (
                (low is not None and low < 3)
                or (low is None and box[3] > 0.87 and box[3] - box[1] > 0.15)
            )
        ):
            if track.label in ANIMALS:
                kind = HazardKind.ANIMAL
            if low is not None and low < 1.2:
                severity = Severity.CRITICAL
        elif (
            track.label in {"person", "chair"}
            and camera_stable
            and persistent_obstruction(track, rules)
        ):
            # A seated or partially visible person may not match a standing
            # height estimate. Report only the apparent obstruction.
            dist, ttc = None, None
        else:
            return None
        return Hazard(
            kind,
            severity,
            direction,
            dist,
            ttc,
            detection.score,
            "vision",
            track.track_id,
            frame.t_ms,
            detail=track.label
            if kind == HazardKind.OBSTACLE and track.label in {"person", "chair"}
            else None,
            metric_distance=(
                dist is not None
                and estimate.quality == "calibrated"
                and self._heights.get(track.label) is not None
                and estimate.upper_m is not None
                and estimate.lower_m is not None
                and estimate.upper_m - estimate.lower_m < 1
            ),
        )
