"""Normalize and compare only explicitly enrolled templates."""

from collections.abc import Mapping

import numpy as np
from numpy.typing import NDArray

Vector = NDArray[np.float32]


def unit(values: Vector) -> Vector:
    norm = float(np.linalg.norm(values))
    if values.shape != (128,) or not np.isfinite(norm) or norm < 1e-6:
        raise ValueError("Invalid face vector.")
    return values / norm


def match(probe: Vector, people: Mapping[str, list[Vector]], threshold: float = 0.55) -> str | None:
    """Require both an absolute threshold and a lead over other matches."""
    query = unit(probe)
    scores = sorted(
        (float(query @ unit(np.mean([unit(v) for v in vectors[-10:]], axis=0))), name)
        for name, vectors in people.items()
    )
    if (
        not scores
        or scores[-1][0] < threshold
        or (len(scores) > 1 and scores[-1][0] - scores[-2][0] < 0.05)
    ):
        return None
    return scores[-1][1]
