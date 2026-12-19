"""Time-bounded, severity-ordered alert arbitration."""

from dataclasses import dataclass
from heapq import heapify, heappop, heappush

from floodlight.core.types import Announcement, Severity


@dataclass(frozen=True)
class _Alert:
    announcement: Announcement
    t_ms: int
    distance_m: float | None


class AlertArbiter:
    def __init__(self, cooldown_s: tuple[float, float, float] = (15, 5, 2)) -> None:
        self._cooldown_ms = tuple(round(seconds * 1000) for seconds in cooldown_s)
        self._queue: list[tuple[int, int, int, _Alert]] = []
        self._played: dict[str, _Alert] = {}
        self._sequence = 0

    def submit(
        self, announcement: Announcement, t_ms: int, distance_m: float | None = None
    ) -> None:
        """Queue an announcement using monotonic milliseconds."""
        self._sequence += 1
        heappush(
            self._queue,
            (
                -int(announcement.severity),
                t_ms,
                self._sequence,
                _Alert(
                    announcement,
                    t_ms,
                    announcement.distance_m if distance_m is None else distance_m,
                ),
            ),
        )

    def cancel(self, key: str) -> None:
        """Remove queued announcements for a condition that no longer applies."""
        self._queue = [item for item in self._queue if item[3].announcement.dedupe_key != key]
        heapify(self._queue)

    def cancel_prefix(self, prefix: str) -> None:
        """Discard optional messages for a stopped activity."""
        self._queue = [
            item for item in self._queue if not item[3].announcement.dedupe_key.startswith(prefix)
        ]
        heapify(self._queue)

    def pop(self, t_ms: int, playing: Severity | None = None) -> Announcement | None:
        """Select the next live alert, preempting lower severity only."""
        self._queue = [item for item in self._queue if item[3].announcement.expires_ms > t_ms]
        heapify(self._queue)
        self._played = {
            key: alert
            for key, alert in self._played.items()
            if t_ms - alert.t_ms < max(self._cooldown_ms)
        }
        while self._queue:
            alert = self._queue[0][3]
            notice = alert.announcement
            if playing is not None and (
                playing >= notice.severity or (not notice.interrupt and playing != Severity.INFO)
            ):
                return None
            heappop(self._queue)
            previous = self._played.get(notice.dedupe_key)
            if previous is not None:
                escalated = notice.severity > previous.announcement.severity
                nearer = (
                    alert.distance_m is not None
                    and previous.distance_m is not None
                    and previous.distance_m > 0
                    and alert.distance_m <= previous.distance_m / 2
                )
                fresh = t_ms - previous.t_ms >= self._cooldown_ms[notice.severity]
                if not (fresh or nearer or escalated):
                    continue
            self._played[notice.dedupe_key] = _Alert(notice, t_ms, alert.distance_m)
            return notice
        return None
