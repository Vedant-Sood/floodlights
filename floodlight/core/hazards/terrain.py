"""Conservative terrain cues from per-frame relative inverse depth."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from floodlight.core.geometry import in_corridor
from floodlight.core.types import Box, Hazard, HazardKind, Severity


@dataclass(frozen=True)
class TerrainRules:
    edge: float = 0.2
    span: float = 0.3
    persist: int = 3
    near: float = 0.82
    corridor_near: float = 0.5
    corridor_far: float = 0.2
    max_gap_ms: float = 750


def normalize(depth: NDArray[np.float32]) -> NDArray[np.float32]:
    """Scale inverse depth to 0 to 1; greater means nearer."""
    if depth.ndim != 2 or not depth.size or not np.isfinite(depth).all():
        raise ValueError("Invalid model depth output.")
    far, near = np.percentile(depth, [2, 98])
    if near - far <= 1e-5:
        return np.zeros_like(depth)
    return np.asarray(np.clip((depth - far) / (near - far), 0, 1), dtype=np.float32)


def _occupied(boxes: Sequence[Box], y_frac: float) -> bool:
    return any(
        left < 0.59 and right > 0.41 and top <= y_frac <= bottom
        for left, top, right, bottom in boxes
    )


class TerrainHazards:
    def __init__(self, rules: TerrainRules) -> None:
        self._rules = rules
        self._streaks: dict[HazardKind, int] = {}
        self._previous_ms: int | None = None

    def evaluate(
        self, raw_depth: NDArray[np.float32], boxes: Sequence[Box], t_ms: int
    ) -> list[Hazard]:
        """Yield persistent terrain cues in the camera corridor."""
        depth = normalize(raw_depth)
        rows, cols = depth.shape
        if rows < 12 or cols < 10:
            return []
        if self._previous_ms is not None and t_ms - self._previous_ms > self._rules.max_gap_ms:
            self._streaks.clear()
        self._previous_ms = t_ms
        rules = self._rules
        start = rows // 2
        edges, drops = [], []
        for row in range(start, rows - 1):
            y = (row + 1) / rows
            columns = np.asarray(
                [
                    in_corridor((col + 0.5) / cols, y, rules.corridor_near, rules.corridor_far)
                    for col in range(cols)
                ],
                dtype=np.bool_,
            )
            change = depth[row + 1, columns] - depth[row, columns]
            if not change.size:
                continue
            rising = float(np.mean(change >= rules.edge))
            falling = float(np.mean(change <= -rules.edge))
            if max(rising, falling) >= rules.span:
                edges.append((row, 1 if rising >= falling else -1))
            if row >= 2 * rows // 3 and falling >= rules.span:
                drops.append(row)
        candidates: set[HazardKind] = set()
        for direction in (1, -1):
            positions = [row for row, sign in edges if sign == direction]
            gaps = np.diff(positions)
            if len(gaps) >= 2 and np.min(gaps) >= 2 and np.max(gaps) <= 1.5 * np.min(gaps):
                candidates.add(HazardKind.STAIRS_DOWN if direction == -1 else HazardKind.STAIRS_UP)
        center = depth[:, round(cols * 0.4) : round(cols * 0.6)]
        upper_rows = slice(max(1, rows // 9), rows // 3)
        middle_rows = slice(rows // 2, rows * 3 // 4)
        sides = np.concatenate((depth[:, : cols // 4], depth[:, -cols // 4 :]), axis=1)
        upper = center[upper_rows]
        middle = center[middle_rows]
        floor = center[rows * 3 // 4 :]
        localized_obstacle = (
            (middle >= rules.near).mean() >= rules.span
            and np.median(middle) >= np.median(floor) + rules.edge
            and np.median(middle) >= np.median(sides[middle_rows]) + rules.edge
            and not _occupied(boxes, 0.62)
        )
        if drops and HazardKind.STAIRS_DOWN not in candidates and not localized_obstacle:
            candidates.add(HazardKind.DROP_OFF)
        if (
            (upper >= rules.near).mean() >= rules.span
            and np.median(upper) >= np.median(floor) + rules.edge
            and np.median(upper) >= np.median(sides[upper_rows]) + rules.edge
            and not _occupied(boxes, 0.25)
        ):
            candidates.add(HazardKind.HEAD_HEIGHT)
        if localized_obstacle and not candidates:
            candidates.add(HazardKind.OBSTACLE)
        self._streaks = {kind: self._streaks.get(kind, 0) + 1 for kind in candidates}
        return [
            Hazard(kind, Severity.WARNING, 0, None, None, 0.55, "vision", None, t_ms)
            for kind, streak in sorted(self._streaks.items())
            if streak >= rules.persist
        ]
