"""CPU YuNet decoding and five-landmark SFace alignment."""

import cv2
import numpy as np
from numpy.typing import NDArray

from floodlight.core.people import Vector, unit
from floodlight.models.adapters.commands import optional_session

_TARGET = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ],
    dtype=np.float32,
)


def embedding(aligned: NDArray[np.uint8]) -> Vector:
    model = optional_session("sface")
    rgb = cv2.cvtColor(aligned, cv2.COLOR_BGR2RGB).astype(np.float32)
    result = model.run(["fc1"], {"data": rgb.transpose(2, 0, 1)[None]})[0]
    return unit(np.asarray(result[0], dtype=np.float32))


def faces(image: NDArray[np.uint8]) -> list[Vector | None]:
    """Return a probe or an unknown marker per detected face, without storage."""
    h, w = image.shape[:2]
    scale = 640 / max(h, w)
    blob = np.zeros((640, 640, 3), dtype=np.float32)
    rh, rw = round(h * scale), round(w * scale)
    blob[:rh, :rw] = cv2.resize(image, (rw, rh))
    outputs = optional_session("yunet").run(None, {"input": blob.transpose(2, 0, 1)[None]})
    boxes, scores, points = [], [], []
    for j, stride in enumerate((8, 16, 32)):
        cls, obj, box, kps = [np.asarray(outputs[j + i][0]) for i in (0, 3, 6, 9)]
        if not all(np.isfinite(x).all() for x in (cls, obj, box, kps)):
            raise ValueError("Invalid face detection.")
        confidence = np.sqrt(cls.clip(0, 1) * obj.clip(0, 1)).ravel()
        for idx in np.flatnonzero(confidence >= 0.9):
            row, col = divmod(int(idx), 640 // stride)
            origin = np.array([col, row])
            center = (origin + box[idx, :2]) * stride / scale
            size = np.exp(box[idx, 2:].clip(-10, 10)) * stride / scale
            boxes.append([*(center - size / 2), *size])
            scores.append(float(confidence[idx]))
            points.append(((origin + kps[idx].reshape(5, 2)) * stride / scale).astype(np.float32))
    probes: list[Vector | None] = []
    for index in np.asarray(cv2.dnn.NMSBoxes(boxes, scores, 0.89, 0.3), dtype=int).ravel():
        x, y, bw, bh = boxes[index]
        probes.append(None)
        if min(bw, bh) < 40 or x < 0 or y < 0 or x + bw > w or y + bh > h:
            continue
        matrix, _ = cv2.estimateAffinePartial2D(points[index], _TARGET, method=cv2.LMEDS)
        if (
            matrix is None
            or np.linalg.norm(
                points[index] @ matrix[:, :2].T + matrix[:, 2] - _TARGET, axis=1
            ).max()
            > 7
        ):
            continue
        crop = cv2.warpAffine(image, matrix, (112, 112))
        if cv2.Laplacian(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), cv2.CV_32F).var() >= 60:
            probes[-1] = embedding(np.asarray(crop, dtype=np.uint8))
    return probes
