"""Local route files, timed GPX replay and live NMEA GGA input."""

import json
import math
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from threading import Event

import serial

from floodlight.core.guidance import ACTIONS, coordinate, distance
from floodlight.core.types import Coordinate, Fix, Route, RouteStep
from floodlight.io.replay import ReplayClock, monotonic_ms


def manual(value: str) -> Coordinate:
    lat, lon = value.split(",")
    return coordinate(float(lat), float(lon))


def route_from_points(points: list[Coordinate], actions: dict[int, str]) -> Route:
    if len(points) < 2 or len(points) > 10000 or len(actions) > 500:
        raise ValueError("Invalid route length.")
    if 0 in actions or actions.get(len(points) - 1, "arrive") != "arrive":
        raise ValueError("Maneuvers must be intermediate waypoints.")
    actions = {**actions, len(points) - 1: "arrive"}
    steps = []
    total = length = 0.0
    for i in range(1, len(points)):
        length += distance(points[i - 1], points[i])
        if i in actions:
            action = actions[i]
            if action not in ACTIONS:
                raise ValueError("Unsupported maneuver.")
            steps.append(RouteStep(action, points[i], length, action == "crossing"))
            total += length
            length = 0.0
    return Route(tuple(points), tuple(steps), total, 0)


def saved(path: Path) -> Route:
    if path.stat().st_size > 2000000:
        raise ValueError("Route too large.")
    data = json.loads(path.read_text(encoding="utf-8"))
    points = [coordinate(float(p["lat"]), float(p["lon"])) for p in data["points"]]
    actions = {i: p["action"] for i, p in enumerate(data["points"]) if "action" in p}
    return route_from_points(points, actions)


def gpx(path: Path, stop: Event, clock: ReplayClock, speed: float = 1) -> Iterator[Fix]:
    if path.stat().st_size > 5000000 or not 0 < speed <= 100:
        raise ValueError("Invalid GPX size or speed.")
    data = path.read_bytes()
    if b"<!DOCTYPE" in data.upper() or b"\0" in data:
        raise ValueError("Unsupported XML.")
    start = None
    last = -1
    for point in ET.fromstring(data).iterfind(".//{*}trkpt"):
        time = point.findtext("{*}time")
        if not time:
            raise ValueError("GPX timestamps required.")
        stamp = datetime.fromisoformat(time.replace("Z", "+00:00")).timestamp()
        if start is None:
            start = stamp
        elapsed = round((stamp - start) * 1000 / speed)
        if elapsed <= last:
            raise ValueError("GPX timestamps must increase.")
        last = elapsed
        lat, lon = coordinate(float(point.attrib["lat"]), float(point.attrib["lon"]))
        if not clock.wait_until(elapsed, stop):
            return
        yield Fix(lat, lon, 5, None, clock.start_ms + elapsed)
    if start is None:
        raise ValueError("Expected a GPX track.")


def parse_gga(line: str, now: int) -> Fix | None:
    """Accept checksummed GPS/GNSS fixes. HDOP conversion is approximate."""
    try:
        body, check = line.strip().split("*")
        checksum = 0
        for c in body[1:]:
            checksum ^= ord(c)
        fields = body.split(",")
        if (
            fields[0] not in {"$GPGGA", "$GNGGA"}
            or checksum != int(check, 16)
            or fields[6] not in {"1", "2", "4", "5"}
        ):
            return None

        def degrees(raw: str, side: str, valid: tuple[str, str]) -> float:
            d, m = divmod(float(raw), 100)
            if side not in valid or not 0 <= m < 60 or d < 0:
                raise ValueError
            return (d + m / 60) * (1 if side == valid[0] else -1)

        lat, lon = coordinate(
            degrees(fields[2], fields[3], ("N", "S")), degrees(fields[4], fields[5], ("E", "W"))
        )
        dilution = float(fields[8])
        if not math.isfinite(dilution) or dilution <= 0:
            return None
        return Fix(lat, lon, max(5, 5 * dilution), None, now)
    except (ValueError, IndexError):
        return None


def nmea(port: str, stop: Event) -> Iterator[Fix]:
    with serial.Serial(port, 4800, timeout=0.5) as device:
        while not stop.is_set():
            fix = parse_gga(
                device.read_until(size=128).decode("ascii", errors="replace"), monotonic_ms()
            )
            if fix is not None:
                yield fix
