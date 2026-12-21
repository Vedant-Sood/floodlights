"""One-to-one evaluation of time-labelled events at software dispatch."""

from collections import defaultdict, deque
from dataclasses import dataclass, field
from math import ceil
from statistics import fmean
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from floodlight.core.types import HazardKind, Severity

GRACE_MS = 500


class Label(BaseModel):
    """A frozen event window in media milliseconds. Optional geometry is at onset."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)
    t_start_ms: int = Field(strict=True, ge=0)
    t_end_ms: int = Field(strict=True, ge=0)
    kind: HazardKind
    severity_min: Severity
    closest_ms: int | None = Field(None, strict=True, ge=0)
    bearing_deg: float | None = Field(None, strict=True, ge=-180, le=180)
    distance_m: float | None = Field(None, strict=True, gt=0)

    @field_validator("severity_min", mode="before")
    @classmethod
    def parse_level(cls, value: object) -> Severity:
        if isinstance(value, str) and value.upper() in Severity.__members__:
            return Severity[value.upper()]
        if isinstance(value, int) and not isinstance(value, bool):
            return Severity(value)
        raise ValueError("Expected a severity name or enum value.")

    @model_validator(mode="after")
    def coherent(self) -> Self:
        if self.t_end_ms < self.t_start_ms:
            raise ValueError("Reversed label window.")
        if self.closest_ms is not None and self.closest_ms < self.t_start_ms:
            raise ValueError("Closest approach precedes onset.")
        if self.kind == HazardKind.SIGNAL_STATE:
            raise ValueError("Signal state is diagnostic only.")
        return self


@dataclass(frozen=True)
class Dispatch:
    """One hazard selected for output, with timestamps relative to replay start."""

    kind: HazardKind
    severity: Severity
    t_ms: int
    capture_ms: int
    bearing_deg: float | None = None
    distance_m: float | None = None


def _eligible(label: Label, alert: Dispatch) -> bool:
    return (
        alert.kind == label.kind
        and label.t_start_ms <= alert.capture_ms <= alert.t_ms <= label.t_end_ms + GRACE_MS
    )


def match(labels: list[Label], alerts: list[Dispatch]) -> dict[int, int]:
    """Maximize timely matches first. Then match remaining events within grace.

    Process critical events and early deadlines first. Reassign a prior
    match only if it can keep a distinct eligible dispatch. Keep scenarios
    separate. A grace match can never displace an on-time one.
    """
    order = sorted(range(len(labels)), key=lambda i: (-labels[i].severity_min, labels[i].t_end_ms))
    chronological = sorted(range(len(alerts)), key=lambda j: alerts[j].t_ms)
    taken: dict[int, int] = {}
    for late in (False, True):
        locked = set(taken)
        eligible = {
            i: [
                j
                for j in chronological
                if j not in locked
                and _eligible(labels[i], alerts[j])
                and alerts[j].severity >= labels[i].severity_min
                and (alerts[j].t_ms > labels[i].t_end_ms) == late
            ]
            for i in order
            if i not in taken.values()
        }
        for start in eligible:
            queue = deque([start])
            parents: dict[int, tuple[int, int]] = {}
            seen: set[int] = set()
            while queue:
                i = queue.popleft()
                for j in eligible[i]:
                    if j in seen:
                        continue
                    seen.add(j)
                    if j in taken:
                        owner = taken[j]
                        parents[owner] = (i, j)
                        queue.append(owner)
                        continue
                    taken[j] = i
                    while i != start:
                        i, j = parents[i]
                        taken[j] = i
                    queue.clear()
                    break
    return {i: j for j, i in taken.items()}


def _percentiles(values: list[int]) -> dict[str, int] | None:
    if not values:
        return None
    ordered = sorted(values)
    return {
        "samples": len(values),
        **{
            name: ordered[ceil(q * len(ordered)) - 1]
            for name, q in (("p50", 0.50), ("p95", 0.95), ("p99", 0.99), ("max", 1))
        },
    }


def _rate(count: int, duration_ms: int) -> float | None:
    return count * 60000 / duration_ms if duration_ms else None


@dataclass
class _Category:
    events: int = 0
    alerts: int = 0
    matched: int = 0
    critical: int = 0
    missed_critical: int = 0
    late: int = 0
    late_critical: int = 0
    duplicates: int = 0
    below_minimum: int = 0
    onset_ms: list[int] = field(default_factory=list)
    lead_ms: list[int] = field(default_factory=list)
    bearing_errors: list[float] = field(default_factory=list)
    distance_errors: list[float] = field(default_factory=list)

    def record(self, label: Label, alert: Dispatch | None) -> None:
        self.events += 1
        critical = label.severity_min == Severity.CRITICAL
        self.critical += int(critical)
        if alert is None:
            self.missed_critical += int(critical)
            return
        self.matched += 1
        if alert.t_ms > label.t_end_ms:
            self.late += 1
            self.late_critical += int(critical)
        self.onset_ms.append(alert.t_ms - label.t_start_ms)
        if label.closest_ms is not None:
            self.lead_ms.append(label.closest_ms - alert.t_ms)
        if label.bearing_deg is not None and alert.bearing_deg is not None:
            self.bearing_errors.append(
                abs((alert.bearing_deg - label.bearing_deg + 180) % 360 - 180)
            )
        if label.distance_m is not None and alert.distance_m is not None:
            self.distance_errors.append(abs(alert.distance_m - label.distance_m))

    def report(self) -> dict[str, Any]:
        return {
            "events": self.events,
            "alerts": self.alerts,
            "matched": self.matched,
            "missed": self.events - self.matched,
            "false_alerts": self.alerts - self.matched,
            "precision": self.matched / self.alerts if self.alerts else None,
            "recall": self.matched / self.events if self.events else None,
            "timely_recall": (self.matched - self.late) / self.events if self.events else None,
            "critical": self.critical,
            "missed_critical": self.missed_critical,
            "late": self.late,
            "late_critical": self.late_critical,
            "duplicates": self.duplicates,
            "duplicates_per_event": self.duplicates / self.events if self.events else None,
            "below_minimum": self.below_minimum,
            "onset_to_dispatch_ms": _percentiles(self.onset_ms),
            "lead_ms": _percentiles(self.lead_ms),
            "bearing_samples": len(self.bearing_errors),
            "distance_samples": len(self.distance_errors),
            "mean_absolute_bearing_error_deg": fmean(self.bearing_errors)
            if self.bearing_errors
            else None,
            "mean_absolute_distance_error_m": fmean(self.distance_errors)
            if self.distance_errors
            else None,
        }


class Measurements:
    """Aggregate per-kind counts without storing imagery, text or location."""

    def __init__(self) -> None:
        self._rows: dict[HazardKind, _Category] = defaultdict(_Category)
        self._duration = self._negative = self._false = self._negative_false = 0

    def add(
        self,
        labels: list[Label],
        alerts: list[Dispatch],
        duration_ms: int,
        *,
        degraded: bool = False,
    ) -> None:
        """Score one independent clip. Degraded negatives cannot establish a clean rate."""
        pairs = match(labels, alerts)
        used = set(pairs.values())
        self._duration += duration_ms
        negative = not labels and not degraded
        if negative:
            self._negative += duration_ms
        for i, label in enumerate(labels):
            self._rows[label.kind].record(label, alerts[pairs[i]] if i in pairs else None)
        for j, alert in enumerate(alerts):
            row = self._rows[alert.kind]
            row.alerts += 1
            if j in used:
                continue
            if alert.severity >= Severity.WARNING:
                self._false += 1
                self._negative_false += int(negative)
            candidates = [label for label in labels if _eligible(label, alert)]
            if any(alert.severity >= label.severity_min for label in candidates):
                row.duplicates += 1
            elif candidates:
                row.below_minimum += 1

    def report(self) -> dict[str, Any]:
        """Summarize software dispatch. Undefined metrics are null."""
        rows = self._rows.values()
        critical = sum(r.critical for r in rows)
        missed = sum(r.missed_critical for r in rows)
        late = sum(r.late_critical for r in rows)
        return {
            "duration_ms": self._duration,
            "negative_usable_ms": self._negative,
            "events": sum(r.events for r in rows),
            "matched": sum(r.matched for r in rows),
            "late": sum(r.late for r in rows),
            "duplicates": sum(r.duplicates for r in rows),
            "critical_events": critical,
            "missed_critical": missed,
            "late_critical": late,
            "timely_critical_recall": (critical - missed - late) / critical if critical else None,
            "false_alerts_per_minute": _rate(self._false, self._duration),
            "negative_false_alerts_per_minute": _rate(self._negative_false, self._negative),
            "per_kind": {kind.value: row.report() for kind, row in sorted(self._rows.items())},
        }
