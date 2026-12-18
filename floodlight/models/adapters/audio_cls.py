"""YAMNet ONNX audio classifier for local float32 PCM."""

from collections.abc import Mapping

import numpy as np
import onnxruntime as ort
from numpy.typing import NDArray


class YamNet:
    def __init__(self, session: ort.InferenceSession, labels: Mapping[int, str]) -> None:
        self._session = session
        self._input = session.get_inputs()[0].name
        self._output = session.get_outputs()[0].name
        self._labels = labels

    def __call__(self, pcm16k: NDArray[np.float32], t_ms: int) -> list[tuple[str, float]]:
        if pcm16k.shape != (15360,) or not np.isfinite(pcm16k).all():
            raise ValueError("YAMNet requires 960 ms of finite 16 kHz mono input.")
        raw = np.asarray(self._session.run([self._output], {self._input: pcm16k})[0])
        if raw.ndim != 2 or raw.shape[1] != 521 or not raw.shape[0] or not np.isfinite(raw).all():
            raise ValueError("Invalid YAMNet class scores.")
        scores = raw.max(axis=0)
        return [(label, float(scores[index])) for index, label in self._labels.items()]
