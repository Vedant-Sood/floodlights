"""Per-class detection metrics for single frames, separate from alert evaluation."""

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite

from floodlight.core.geometry import iou
from floodlight.core.types import Box, Detection


@dataclass
class Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    def report(self) -> dict[str, float | None]:
        predicted = self.tp + self.fp
        actual = self.tp + self.fn
        return {
            "tp": self.tp,
            "fp": self.fp,
            "fn": self.fn,
            "precision": self.tp / predicted if predicted else None,
            "recall": self.tp / actual if actual else None,
        }


def _validate(label: str, box: Box) -> None:
    left, top, right, bottom = box
    if not label.strip() or not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        raise ValueError("Expected a class and normalized xyxy coordinates.")


def score_frame(
    totals: dict[str, Counts], truth: Sequence[tuple[str, Box]], predictions: Sequence[Detection]
) -> None:
    """Match once per label in descending score order, with inclusive IoU 0.5."""
    for label, box in truth:
        _validate(label, box)
    for prediction in predictions:
        _validate(prediction.label, prediction.box_xyxy)
        if not isfinite(prediction.score):
            raise ValueError("Invalid detection score.")

    remaining = list(truth)
    for prediction in sorted(predictions, key=lambda p: p.score, reverse=True):
        counts = totals.setdefault(prediction.label, Counts())
        candidates = (
            (iou(box, prediction.box_xyxy), index)
            for index, (label, box) in enumerate(remaining)
            if label == prediction.label
        )
        overlap, match = max(candidates, default=(0.0, -1))
        if overlap >= 0.5:
            counts.tp += 1
            remaining.pop(match)
        else:
            counts.fp += 1
    for label, _ in remaining:
        totals.setdefault(label, Counts()).fn += 1
