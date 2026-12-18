"""Template descriptions from current observations, never crossing guidance."""

from collections.abc import Sequence

from floodlight.core.geometry import in_corridor
from floodlight.core.types import Detection


def describe(
    objects: Sequence[Detection], ahead: bool, limit: int = 3, near: float = 0.5, far: float = 0.2
) -> str:
    candidates = []
    for obj in objects:
        if obj.label == "traffic light":
            continue
        x1, y1, x2, y2 = obj.box_xyxy
        x = (x1 + x2) / 2
        if ahead and not in_corridor(x, y2, near, far):
            continue
        side = "left" if x < 0.35 else "right" if x > 0.65 else "ahead"
        candidates.append(((x2 - x1) * (y2 - y1), f"{obj.label} {side}"))
    if not candidates:
        return "No matching objects detected. Hazards may still be present."
    return (
        "Possible objects. "
        + ", ".join(text for _, text in sorted(candidates, reverse=True)[:limit])
        + ". Distance uncertain."
    )
