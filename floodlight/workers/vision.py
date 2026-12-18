"""Desktop tracking, calibration, and background-motion checks."""

import logging
from collections.abc import Callable
from dataclasses import dataclass, replace

import cv2
import numpy as np
from numpy.typing import NDArray

from floodlight.core.calibration import CameraCalibration
from floodlight.core.hazards.vision import VisionHazards, signal_color
from floodlight.core.tracker import Tracker
from floodlight.core.types import Box, Detection, Detector, Frame, Hazard


@dataclass(frozen=True)
class Mount:
    hfov_deg: float = 70
    height_m: float = 1.2
    pitch_deg: float = 0
    roll_deg: float = 0
    profile: CameraCalibration | None = None


class BackgroundMotion:
    def __init__(self) -> None:
        self._previous: NDArray[np.uint8] | None = None
        self._exclude: tuple[Box, ...] = ()
        self._t_ms: int | None = None

    def stable(self, frame: Frame, boxes: tuple[Box, ...]) -> bool:
        """Use optical flow outside recent detections to reject shake and turns."""
        height, width = 90, 160
        gray = np.asarray(
            cv2.cvtColor(cv2.resize(frame.image, (width, height)), cv2.COLOR_BGR2GRAY),
            dtype=np.uint8,
        )
        last, last_boxes, last_ms = self._previous, self._exclude, self._t_ms
        self._previous, self._exclude, self._t_ms = gray, boxes, frame.t_ms
        if last is None or last_ms is None or not 0 < frame.t_ms - last_ms <= 350:
            return False
        if abs(float(gray.mean()) - float(last.mean())) > 30:
            return False
        mask = np.full_like(last, 255)
        for x1, y1, x2, y2 in last_boxes:
            mask[
                max(0, int(y1 * height) - 4) : int(y2 * height) + 4,
                max(0, int(x1 * width) - 4) : int(x2 * width) + 4,
            ] = 0
        points = cv2.goodFeaturesToTrack(last, 72, 0.015, 5, mask=mask)
        if points is None or len(points) < 8:
            return False
        current, status, _ = cv2.calcOpticalFlowPyrLK(last, gray, points, None)
        if current is None or status is None:
            return False
        accepted = status.reshape(-1) == 1
        if int(accepted.sum()) < 8:
            return False
        delta = (current - points).reshape(-1, 2)[accepted]
        median = np.median(delta, axis=0)
        spread = np.percentile(np.linalg.norm(delta - median, axis=1), 80)
        return float(np.linalg.norm(median)) <= 3 and float(spread) <= 4


class VisionWorker:
    def __init__(
        self,
        detector: Detector,
        hazards: VisionHazards,
        mount: Mount = Mount(),
        *,
        diagnostics: bool = False,
        observe: Callable[[Frame, list[Detection]], None] | None = None,
        fresh: Callable[[int], bool] | None = None,
    ) -> None:
        self._observe = observe
        self._fresh = fresh
        self._detector = detector
        self._hazards = hazards
        self._tracker = Tracker()
        self._mount = mount
        self._motion = BackgroundMotion()
        self._diagnostics = diagnostics
        self._previous_calibration: CameraCalibration | None = None

    def calibration(self, frame: Frame) -> tuple[CameraCalibration, bool]:
        """Select a profile only when the source and configured mounting match."""
        height, width = frame.image.shape[:2]
        mount = self._mount
        profile = mount.profile
        approximate = CameraCalibration.approximate(
            width,
            height,
            mount.hfov_deg,
            mount.height_m,
            mount.pitch_deg,
            frame.camera_id,
            mount.roll_deg,
        )
        if profile is None:
            return approximate, True
        if profile.matches(
            width, height, frame.camera_id, mount.height_m, mount.pitch_deg, mount.roll_deg
        ):
            return profile, True
        return approximate, False

    def process(self, frame: Frame) -> tuple[list[Hazard], tuple[Box, ...]]:
        """Track calibrated detections and keep traffic colors in developer diagnostics."""
        calibration, valid = self.calibration(frame)
        if calibration != self._previous_calibration:
            self._tracker = Tracker()
            self._motion = BackgroundMotion()
            if not valid:
                logging.getLogger("floodlight.vision").warning(
                    "Camera calibration does not match the source or configured mount."
                )
            self._previous_calibration = calibration
        if calibration.distortion:
            camera_matrix = np.asarray(
                [
                    [calibration.fx, 0, calibration.cx],
                    [0, calibration.fy, calibration.cy],
                    [0, 0, 1],
                ],
                dtype=np.float64,
            )
            distortion = np.asarray(calibration.distortion, dtype=np.float64)
            frame = replace(
                frame,
                image=np.asarray(
                    cv2.undistort(frame.image, camera_matrix, distortion), dtype=np.uint8
                ),
            )
        detections = self._detector(frame)
        if self._fresh is not None and not self._fresh(frame.t_ms):
            return [], ()
        if self._observe:
            self._observe(frame, detections)
        tracks = self._tracker.update(detections, frame.t_ms)
        boxes = tuple(d.box_xyxy for d in detections)
        stable = self._motion.stable(frame, boxes) and valid
        if self._diagnostics:
            self._log_signal_colors(
                frame, [d.box_xyxy for d in detections if d.label == "traffic light"]
            )
        return self._hazards.evaluate(frame, tracks, calibration, camera_stable=stable), boxes

    @staticmethod
    def _log_signal_colors(frame: Frame, boxes: list[Box]) -> None:
        height, width = frame.image.shape[:2]
        for x1, y1, x2, y2 in boxes:
            crop = frame.image[
                int(y1 * height) : int(y2 * height), int(x1 * width) : int(x2 * width)
            ]
            if crop.size:
                hsv = np.asarray(cv2.cvtColor(crop, cv2.COLOR_BGR2HSV), dtype=np.uint8)
                logging.getLogger("floodlight.vision").info(
                    "Developer-only traffic light color candidate: %s",
                    signal_color(hsv),
                )
