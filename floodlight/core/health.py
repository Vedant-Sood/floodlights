"""Deterministic degradation and recovery transition tracking."""

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class HealthEvent:
    issue: str
    message_id: str
    args: tuple[tuple[str, str], ...] = ()


class Health:
    def __init__(self, repeat_ms: int = 30_000) -> None:
        self._repeat_ms = repeat_ms
        self._last: dict[str, tuple[HealthEvent, int]] = {}

    def evaluate(self, issues: Mapping[str, HealthEvent], t_ms: int) -> list[HealthEvent]:
        """Emit new or recurring failures and aggregate recovery once."""
        events: list[HealthEvent] = []
        previous = self._last
        self._last = {}
        for key, issue in issues.items():
            old, stamp = previous.get(key, (None, 0))
            if old != issue or t_ms - stamp >= self._repeat_ms:
                events.append(issue)
                stamp = t_ms
            self._last[key] = (issue, stamp)
        if previous and not issues:
            events.append(HealthEvent("resumed", "resumed"))
        return events
