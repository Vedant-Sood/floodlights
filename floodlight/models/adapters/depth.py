"""ONNX Depth Anything V2 relative inverse-depth inference."""

import cv2
import numpy as np
import onnxruntime as ort
from numpy.typing import NDArray

from floodlight.core.types import Frame


class DepthAnything:
    def __init__(self, session: ort.InferenceSession, long_side: int = 224) -> None:
        self._session = session
        self._input = session.get_inputs()[0].name
        self._long_side = long_side
        self._mean = np.asarray((0.485, 0.456, 0.406), dtype=np.float32)
        self._std = np.asarray((0.229, 0.224, 0.225), dtype=np.float32)

    def __call__(self, frame: Frame) -> NDArray[np.float32]:
        height, width = frame.image.shape[:2]
        scale = self._long_side / max(height, width)
        size = (max(14, 14 * round(width * scale / 14)), max(14, 14 * round(height * scale / 14)))
        image = cv2.cvtColor(
            cv2.resize(frame.image, size, interpolation=cv2.INTER_CUBIC), cv2.COLOR_BGR2RGB
        )
        pixels = (image.astype(np.float32) / 255 - self._mean) / self._std
        output = np.asarray(
            self._session.run(None, {self._input: pixels.transpose(2, 0, 1)[None]})[0]
        )
        if output.shape != (1, size[1], size[0]) or not np.isfinite(output).all():
            raise ValueError("Invalid Depth Anything output.")
        depth = output[0]
        return np.asarray(cv2.resize(depth, (96, 54)), dtype=np.float32)
