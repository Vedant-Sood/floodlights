"""Capture BGR frames from a webcam or replay a local video."""

from collections.abc import Generator
from pathlib import Path
from threading import Event

import cv2
import numpy as np

from floodlight.config import Camera
from floodlight.core.types import Clock, Frame
from floodlight.io.replay import ReplayClock


def frames(
    source: int | Path,
    settings: Camera,
    clock: Clock,
    stop: Event,
    replay: ReplayClock | None = None,
) -> Generator[Frame, None, None]:
    """Yield BGR frames stamped in monotonic or media-relative milliseconds."""
    live = isinstance(source, int)
    capture = cv2.VideoCapture(source if live else str(source))
    try:
        if not capture.isOpened():
            raise OSError("Camera or video could not be opened.")
        if live:
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, settings.width)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.height)
            capture.set(cv2.CAP_PROP_FPS, settings.fps)
        fps = capture.get(cv2.CAP_PROP_FPS) or settings.fps
        index = 0
        while not stop.is_set():
            ok, image = capture.read()
            if not ok:
                if live:
                    raise OSError("Camera stopped returning frames.")
                return
            relative_ms = round(index * 1000 / fps)
            if not live and replay is not None and not replay.wait_until(relative_ms, stop):
                return
            t_ms = clock() if live else relative_ms + (replay.start_ms if replay else 0)
            yield Frame(
                t_ms, np.asarray(image, dtype=np.uint8), f"camera:{source}" if live else "replay"
            )
            index += 1
    finally:
        capture.release()
