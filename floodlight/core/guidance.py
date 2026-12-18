"""Conservative pedestrian route cues. A route says nothing about path safety."""

import math
from itertools import accumulate, pairwise

from floodlight.core.types import Coordinate, Fix, Route

CAUTION = "Route may not include sidewalks. Use caution."
CROSSING = "Possible crossing nearby. Pause and assess independently."
ACTIONS = {
    "left": "Route bends left",
    "right": "Route bends right",
    "straight": "Route continues straight",
    "turn": "Route changes direction",
    "arrive": "Destination waypoint",
    "crossing": CROSSING,
}


def coordinate(lat: float, lon: float) -> Coordinate:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Invalid coordinates.")
    return lat, lon


def distance(a: Coordinate, b: Coordinate) -> float:
    """Great-circle distance in meters."""
    lat, lon = map(math.radians, a)
    y, x = map(math.radians, b)
    hav = math.sin((lat - y) / 2) ** 2 + math.cos(lat) * math.cos(y) * math.sin((lon - x) / 2) ** 2
    return 12742000 * math.asin(math.sqrt(min(1, hav)))


def heading(a: Coordinate, b: Coordinate) -> float:
    lat, lon = map(math.radians, a)
    y, x = map(math.radians, b)
    return (
        math.degrees(
            math.atan2(
                math.sin(x - lon) * math.cos(y),
                math.cos(lat) * math.sin(y) - math.sin(lat) * math.cos(y) * math.cos(x - lon),
            )
        )
        % 360
    )


def project(at: Coordinate, line: tuple[Coordinate, ...]) -> tuple[float, float]:
    """Return cross-track distance and along-route position in meters."""

    def local(p: Coordinate) -> tuple[float, float]:
        return ((p[1] - at[1] + 180) % 360 - 180) * 111195 * math.cos(math.radians(at[0])), (
            p[0] - at[0]
        ) * 111195

    best = (math.inf, 0.0)
    walked = 0.0
    for a, b in pairwise(line):
        x, y = local(a)
        u, v = local(b)
        dx, dy = u - x, v - y
        length = distance(a, b)
        fraction = max(0.0, min(1.0, -(x * dx + y * dy) / max(dx * dx + dy * dy, 1e-9)))
        best = min(
            best, (math.hypot(x + dx * fraction, y + dy * fraction), walked + length * fraction)
        )
        walked += length
    return best


class Guidance:
    def __init__(self, route: Route):
        if len(route.polyline) < 2 or not route.steps:
            raise ValueError("Missing route.")
        self.route = route
        # Step lengths are computed from the same geometry in route_from_points.
        self.ends = list(accumulate(step.distance_m for step in route.steps))
        if any(step.distance_m <= 0 or not math.isfinite(step.distance_m) for step in route.steps):
            raise ValueError("Invalid step length.")
        self.index = 0
        self.previous: Fix | None = None
        self.last_ms = -1
        self.off_since: int | None = None
        self.reroute = False
        self.last_request = -20000
        self.band = math.inf
        self.arrived = False
        self.weak = False
        self.next = "Waiting for location."

    def update(self, fix: Fix, now: int) -> list[str]:
        self.reroute = False
        if self.arrived:
            return []
        if fix.t_ms <= self.last_ms or not 0 <= now - fix.t_ms <= 5000:
            return []
        self.last_ms = fix.t_ms
        at = coordinate(fix.lat, fix.lon)
        if not 0 <= fix.accuracy_m <= 30:
            self.off_since = None
            self.next = "GPS weak. Guidance paused."
            if self.weak:
                return []
            self.weak = True
            return [self.next]
        self.weak = False
        direction = fix.heading_deg
        if self.previous is None:
            self.previous = fix
        origin = (self.previous.lat, self.previous.lon)
        if distance(origin, at) >= max(5, self.previous.accuracy_m + fix.accuracy_m):
            if direction is None:
                direction = heading(origin, at)
            self.previous = fix
        error, progress = project(at, self.route.polyline)
        if error > 25:
            if self.off_since is None:
                self.off_since = now
            self.next = "Location uncertain. Guidance paused."
            if now - self.off_since >= 5000 and now - self.last_request >= 20000:
                self.last_request = now
                self.reroute = True
                return ["Off route. Guidance paused."]
            return []
        self.off_since = None
        previous_index = self.index
        unannounced = math.isinf(self.band)
        while self.index < len(self.ends) - 1 and progress > self.ends[self.index] + 5:
            self.index += 1
            self.band = math.inf
        if any(
            s.crossing for s in self.route.steps[previous_index + int(not unannounced) : self.index]
        ):
            self.next = CROSSING
            return [CROSSING]
        if (
            fix.accuracy_m <= 10
            and distance(at, self.route.polyline[-1]) <= 10
            and self.ends[-1] - progress <= 12
        ):
            self.arrived = True
            self.next = "Destination nearby. Verify independently."
            return [self.next]
        step = self.route.steps[self.index]
        remaining = max(0.0, self.ends[self.index] - progress)
        cue = CROSSING if step.crossing else ACTIONS.get(step.instruction, ACTIONS["turn"])
        if direction is not None and remaining > 15 and not step.crossing:
            relative = (heading(at, step.end) - direction + 180) % 360 - 180
            side = "left" if relative < -30 else "right" if relative > 30 else "ahead"
            if abs(relative) > 120:
                side = "behind"
            cue += f". Waypoint roughly {side}"
        elif direction is None and remaining > 15 and not step.crossing:
            cardinal = ("north", "east", "south", "west")[round(heading(at, step.end) / 90) % 4]
            cue += f". Waypoint roughly {cardinal}"
        self.next = f"In about {max(5, round(remaining / 5) * 5)} meters. {cue}"
        band = next((r for r in (5, 20, 50) if remaining <= r), math.inf)
        if band >= self.band:
            return []
        self.band = band
        return [self.next]
