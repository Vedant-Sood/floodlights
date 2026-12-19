"""Decode the YOLOX Nano 0.1.1rc0 ONNX graph into portable detections."""

from collections.abc import Mapping

import cv2
import numpy as np
import onnxruntime as ort

from floodlight.core.types import Detection, Frame

SIZE = 416


class YoloX:
    def __init__(
        self,
        session: ort.InferenceSession,
        labels: Mapping[int, str],
        thresholds: Mapping[str, float],
        size: int = SIZE,
    ) -> None:
        self._session = session
        entry = session.get_inputs()[0]
        if entry.shape != [1, 3, size, size] or entry.type != "tensor(float)":
            raise ValueError("Unsupported YOLOX model input.")
        self._name = entry.name
        self._size = size
        self._mean = np.asarray((0.485, 0.456, 0.406), dtype=np.float32)
        self._std = np.asarray((0.229, 0.224, 0.225), dtype=np.float32)
        # Each channel has only 256 possible values. Preserve the exact
        # training normalization while avoiding float image temporaries.
        values = np.arange(256, dtype=np.float32).reshape(1, 256, 1)
        self._lookup = (values / 255 - self._mean) / self._std
        selected = sorted(labels)
        self._ids = np.asarray(selected, dtype=np.int32)
        self._labels = labels
        self._thresholds = np.asarray([thresholds[labels[index]] for index in selected])
        grids, strides = [], []
        for stride in (8, 16, 32):
            y, x = np.indices((size // stride, size // stride))
            grids.append(np.column_stack((x.ravel(), y.ravel())))
            strides.append(np.full(x.size, stride))
        self._grid = np.concatenate(grids)
        self._strides = np.concatenate(strides)[:, None]

    def __call__(self, frame: Frame) -> list[Detection]:
        height, width = frame.image.shape[:2]
        scale = min(self._size / width, self._size / height)
        target = max(1, int(width * scale)), max(1, int(height * scale))
        rgb = cv2.cvtColor(cv2.resize(frame.image, target), cv2.COLOR_BGR2RGB)
        pixels = np.empty((1, 3, self._size, self._size), dtype=np.float32)
        pixels[0] = self._lookup[0, 114, :, None, None]
        pixels[0, :, : target[1], : target[0]] = cv2.LUT(rgb, self._lookup).transpose(2, 0, 1)
        output = self._session.run(None, {self._name: pixels})[0][0]
        if output.shape != (len(self._grid), 85) or not np.isfinite(output).all():
            raise ValueError("Invalid YOLOX model output.")
        class_scores = output[:, 4:5] * output[:, 5 + self._ids]
        ranks = np.argmax(class_scores, axis=1)
        scores = class_scores[np.arange(len(ranks)), ranks]
        selected = np.flatnonzero(np.isfinite(scores) & (scores >= self._thresholds[ranks]))
        predicted = output[selected]
        centers = (predicted[:, :2] + self._grid[selected]) * self._strides[selected]
        dimensions = np.exp(np.clip(predicted[:, 2:4], -10, 10)) * self._strides[selected]
        xywh = np.column_stack((centers - dimensions / 2, dimensions))
        objects: list[Detection] = []
        ids = self._ids[ranks[selected]]
        for label_id in np.unique(ids):
            indices = np.flatnonzero(ids == label_id)
            keep = cv2.dnn.NMSBoxes(
                xywh[indices].tolist(), scores[selected[indices]].tolist(), 0.0, 0.5
            )
            for index in indices[np.asarray(keep, dtype=int).ravel()]:
                x, y, w, h = xywh[index]
                x1, x2 = np.clip((x / target[0], (x + w) / target[0]), 0, 1)
                y1, y2 = np.clip((y / target[1], (y + h) / target[1]), 0, 1)
                if x2 > x1 and y2 > y1:
                    objects.append(
                        Detection(
                            self._labels[label_id],
                            float(scores[selected[index]]),
                            (float(x1), float(y1), float(x2), float(y2)),
                        )
                    )
        return objects
