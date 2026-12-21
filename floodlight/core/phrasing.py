"""Translate hazards into short, directional announcements."""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from floodlight.core.types import Announcement, Hazard, HazardKind, Severity


def clock_hour(bearing_deg: float) -> int:
    """Round clockwise camera-relative bearing to a clock hour."""
    return (math.floor((bearing_deg + 15) / 30) % 12) or 12


@dataclass(frozen=True)
class Phraser:
    text: Mapping[str, str]
    units: Literal["meters", "steps"] = "meters"
    step_length_m: float = 0.7
    directions: Literal["clock", "side"] = "clock"

    def distance(self, distance_m: float) -> str:
        """Round metric estimates into spoken bands."""
        if distance_m < 1:
            return self.text["very_close"]
        if self.units == "steps":
            count = max(1, round(distance_m / self.step_length_m))
            key = "step" if count == 1 else "steps"
        else:
            count = round(distance_m) if distance_m <= 10 else 5 * round(distance_m / 5)
            key = "meter" if count == 1 else "meters"
        return self.text[key].format(count=count)

    def announcement(self, hazard: Hazard) -> Announcement:
        """Format one hazard using action, object, direction and distance."""
        critical = hazard.severity == Severity.CRITICAL
        if hazard.kind == HazardKind.SIGNAL_STATE:
            phrase = self.text["signal_state"].format(state=hazard.detail)
        else:
            label = hazard.kind.value
            if hazard.kind == HazardKind.OBSTACLE and hazard.detail in {"person", "chair"}:
                label = "obstacle_" + hazard.detail
            parts = [self.text[label]]
            if hazard.bearing_deg is not None:
                if self.directions == "side":
                    side = (
                        "left"
                        if hazard.bearing_deg < -15
                        else "right"
                        if hazard.bearing_deg > 15
                        else "ahead"
                    )
                    parts.append(self.text[side])
                else:
                    parts.append(self.text["clock"].format(hour=clock_hour(hazard.bearing_deg)))
            if hazard.distance_m is not None and hazard.metric_distance:
                if not critical:
                    parts.append(self.distance(hazard.distance_m))
                elif hazard.distance_m < 2 and len(" ".join(parts).split()) < 4:
                    parts.append(self.text["close"])
            phrase = ", ".join(parts) + "."
            if critical:
                phrase = f"{self.text['action']} {phrase}"
        direction = "unknown" if hazard.bearing_deg is None else str(clock_hour(hazard.bearing_deg))
        identity = hazard.track_id if hazard.track_id is not None else hazard.detail or direction
        return Announcement(
            phrase,
            hazard.severity,
            hazard.bearing_deg,
            hazard.severity.name.lower(),
            f"{hazard.kind}:{identity}",
            critical,
            hazard.t_ms + (1500 if critical else 3000),
            hazard.t_ms,
            hazard.distance_m,
            hazard_kind=hazard.kind,
            metric_distance=hazard.metric_distance,
        )
