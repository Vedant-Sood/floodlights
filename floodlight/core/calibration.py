"""Portable camera calibration and uncertainty-aware geometric estimates."""

from dataclasses import dataclass
from math import atan2, cos, degrees, radians, sin, tan
from typing import Literal

from floodlight.core.types import Box

Quality = Literal["approximate", "calibrated", "invalid"]


@dataclass(frozen=True, slots=True)
class CameraCalibration:
    width: int
    height: int
    fx: float
    fy: float
    cx: float
    cy: float
    mounting_height_m: float
    pitch_deg: float
    roll_deg: float
    source: str
    quality: Quality
    camera_id: str
    distortion: tuple[float, ...] = ()
    flat_ground_confirmed: bool = False

    @classmethod
    def approximate(
        cls,
        width: int,
        height: int,
        hfov_deg: float,
        height_m: float,
        pitch_deg: float,
        camera_id: str,
        roll_deg: float = 0,
    ) -> "CameraCalibration":
        """Derive provisional intrinsics from horizontal field of view."""
        focal = width / (2 * tan(radians(hfov_deg / 2)))
        return cls(
            width,
            height,
            focal,
            focal,
            width / 2,
            height / 2,
            height_m,
            pitch_deg,
            roll_deg,
            "configured horizontal field of view",
            "approximate",
            camera_id,
        )

    def matches(
        self,
        width: int,
        height: int,
        camera_id: str,
        height_m: float,
        pitch_deg: float,
        roll_deg: float,
    ) -> bool:
        """Validate the camera, image dimensions and configured mount pose."""
        return (
            self.quality != "invalid"
            and (width, height, camera_id) == (self.width, self.height, self.camera_id)
            and abs(height_m - self.mounting_height_m) <= 0.02
            and abs(pitch_deg - self.pitch_deg) <= 1
            and abs(roll_deg - self.roll_deg) <= 1
        )

    def bearing_deg(self, x_frac: float) -> float:
        """Return camera-relative bearing, positive to the right."""
        return degrees(atan2(x_frac * self.width - self.cx, self.fx))


@dataclass(frozen=True, slots=True)
class DistanceEstimate:
    distance_m: float | None
    lower_m: float | None
    upper_m: float | None
    method: str
    quality: Quality
    t_ms: int
    valid: bool


def estimate_distance(
    box: Box,
    calibration: CameraCalibration,
    height_range_m: tuple[float, float] | None,
    t_ms: int,
    *,
    stable: bool,
) -> DistanceEstimate:
    """Estimate plausible bounds without exposing an unvalidated metric claim."""
    x1, y1, x2, y2 = box
    h_px = (y2 - y1) * calibration.height
    w_px = (x2 - x1) * calibration.width
    full = (
        x1 * calibration.width > 2
        and (1 - x2) * calibration.width > 2
        and y1 * calibration.height > 2
        and (1 - y2) * calibration.height > 2
    )
    bounds = None
    ground = None
    if (
        calibration.quality != "invalid"
        and full
        and h_px > 2
        and 0.08 < w_px / h_px < 5
        and height_range_m is not None
    ):
        bounds = (
            calibration.fy * height_range_m[0] / h_px,
            calibration.fy * height_range_m[1] / h_px,
        )
    if (
        calibration.quality == "calibrated"
        and calibration.flat_ground_confirmed
        and stable
        and full
        and h_px > 2
        and w_px > 2
    ):
        x = (((x1 + x2) / 2) * calibration.width - calibration.cx) / calibration.fx
        y = (y2 * calibration.height - calibration.cy) / calibration.fy
        roll = radians(calibration.roll_deg)
        down = atan2(y * cos(roll) + x * sin(roll), 1) + radians(calibration.pitch_deg)
        if radians(8) < down < radians(78):
            ground = calibration.mounting_height_m / tan(down)
    if ground is not None and bounds is not None:
        low, high = bounds
        if not (low * 0.75 <= ground <= high * 1.25):
            return DistanceEstimate(None, None, None, "disagreement", "invalid", t_ms, False)
        return DistanceEstimate(
            ground,
            min(low, ground * 0.8),
            max(high, ground * 1.2),
            "ground-plane checked against object size",
            "calibrated",
            t_ms,
            True,
        )
    if ground is not None:
        return DistanceEstimate(
            ground, ground * 0.75, ground * 1.25, "ground-plane", "calibrated", t_ms, True
        )
    if bounds is not None:
        return DistanceEstimate(
            sum(bounds) / 2, *bounds, "object size range", "approximate", t_ms, True
        )
    return DistanceEstimate(None, None, None, "unavailable", "invalid", t_ms, False)
