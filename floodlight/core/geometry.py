"""Camera-relative geometry for normalized boxes and image coordinates."""

import math

from floodlight.core.types import Box


def iou(left: Box, right: Box) -> float:
    """Return intersection over union for two normalized boxes."""
    overlap = max(0, min(left[2], right[2]) - max(left[0], right[0])) * max(
        0, min(left[3], right[3]) - max(left[1], right[1])
    )
    union = (
        (left[2] - left[0]) * (left[3] - left[1])
        + ((right[2] - right[0]) * (right[3] - right[1]))
        - overlap
    )
    return overlap / union if union > 0 else 0.0


def bearing(x_frac: float, hfov_deg: float) -> float:
    """Return horizontal bearing in degrees, positive toward camera right."""
    return math.degrees(math.atan((2 * x_frac - 1) * math.tan(math.radians(hfov_deg / 2))))


def in_corridor(x_frac: float, y_frac: float, near: float, far: float) -> bool:
    """Test contact within a lower-frame trapezoid."""
    depth = (y_frac - 0.48) / 0.52
    width = far + (near - far) * depth
    return 0 <= depth <= 1 and abs(x_frac - 0.5) <= width / 2
