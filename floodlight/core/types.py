"""Portable interfaces and timestamped values shared by the hazard pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum, StrEnum
from typing import Literal, Protocol

import numpy as np
from numpy.typing import NDArray

Box = tuple[float, float, float, float]
Coordinate = tuple[float, float]


class Severity(IntEnum):
    INFO = 0
    WARNING = 1
    CRITICAL = 2


class HazardKind(StrEnum):
    VEHICLE_APPROACHING = "vehicle_approaching"
    ENGINE_INTENSIFYING = "engine_intensifying"
    VEHICLE_NEAR = "vehicle_near"
    PERSON_COLLISION = "person_collision"
    ANIMAL = "animal"
    OBSTACLE = "obstacle"
    HEAD_HEIGHT = "head_height"
    DROP_OFF = "drop_off"
    STAIRS_UP = "stairs_up"
    STAIRS_DOWN = "stairs_down"
    SIGNAL_STATE = "signal_state"
    HORN = "horn"
    SIREN = "siren"
    ALARM = "alarm"
    SHOUT = "shout"
    GLASS_BREAK = "glass_break"


@dataclass(frozen=True, slots=True)
class Frame:
    t_ms: int
    image: NDArray[np.uint8]
    camera_id: str


@dataclass(frozen=True, slots=True)
class AudioWindow:
    t_ms: int
    pcm16k: NDArray[np.float32]
    segment: int = 0  # Changes when capture loses samples.


@dataclass(frozen=True, slots=True)
class Detection:
    label: str
    score: float
    box_xyxy: Box


@dataclass(slots=True)
class Track:
    track_id: int
    label: str
    box_xyxy: Box
    history: list[tuple[int, Box]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Hazard:
    kind: HazardKind
    severity: Severity
    bearing_deg: float | None
    distance_m: float | None
    ttc_s: float | None
    confidence: float
    source: Literal["vision", "audio", "fused"]
    track_id: int | None
    t_ms: int
    detail: str | None = None
    metric_distance: bool = False


@dataclass(frozen=True, slots=True)
class Announcement:
    text: str
    severity: Severity
    bearing_deg: float | None
    earcon: str | None
    dedupe_key: str
    interrupt: bool
    expires_ms: int
    capture_ms: int | None = None
    distance_m: float | None = None
    displayed: bool = False
    hazard_kind: HazardKind | None = None
    metric_distance: bool = False


@dataclass(frozen=True, slots=True)
class Fix:
    lat: float
    lon: float
    accuracy_m: float
    heading_deg: float | None
    t_ms: int


@dataclass(frozen=True, slots=True)
class Place:
    name: str
    coordinate: Coordinate


@dataclass(frozen=True, slots=True)
class RouteStep:
    instruction: str
    end: Coordinate
    distance_m: float
    crossing: bool = False


@dataclass(frozen=True, slots=True)
class Route:
    polyline: tuple[Coordinate, ...]
    steps: tuple[RouteStep, ...]
    distance_m: float
    duration_s: float


class Clock(Protocol):
    def __call__(self) -> int:
        """Return elapsed monotonic time in milliseconds."""
        ...


class Detector(Protocol):
    def __call__(self, frame: Frame) -> list[Detection]: ...


class AudioClassifier(Protocol):
    def __call__(self, pcm16k: NDArray[np.float32], t_ms: int) -> list[tuple[str, float]]: ...


class MapProvider(Protocol):
    async def search(self, query: str, near: Coordinate) -> list[Place]: ...
    async def route_walk(self, origin: Coordinate, dest: Coordinate) -> Route: ...
    async def reverse_geocode(self, at: Coordinate) -> str: ...
