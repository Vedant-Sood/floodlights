"""Reject stale or non-monotonic results within one sensing stream."""

from dataclasses import dataclass


@dataclass
class Freshness:
    max_age_ms: int
    last_capture_ms: int | None = None
    last_fresh_ms: int | None = None

    def accept(self, capture_ms: int, now_ms: int) -> bool:
        """Accept only results newer than previous accepted results and within budget."""
        if not 0 <= now_ms - capture_ms <= self.max_age_ms:
            return False
        if self.last_capture_ms is not None and capture_ms <= self.last_capture_ms:
            return False
        self.last_capture_ms = capture_ms
        self.last_fresh_ms = now_ms
        return True

    def stale(self, now_ms: int, start_ms: int, interval_ms: float = 0) -> bool:
        """Report loss of decision-worthy output, allowing for the sampling interval."""
        previous = start_ms if self.last_capture_ms is None else self.last_capture_ms
        return now_ms - previous > self.max_age_ms + interval_ms
