"""Monitor independent desktop source and model health."""

from collections import deque
from dataclasses import dataclass, field

from floodlight.core.health import HealthEvent


@dataclass
class SignalHealth:
    start_ms: int
    last_ms: int | None = None
    bad_since_ms: int | None = None
    bad_kind: str | None = None

    def observe(self, t_ms: int, quality: str | None = None) -> None:
        """Record source heartbeat and continuous quality degradation."""
        self.last_ms = t_ms
        if (self.bad_kind is None) != (quality is None):
            self.bad_since_ms = t_ms if quality is not None else None
        self.bad_kind = quality

    def issue(
        self, t_ms: int, lost: str, *, stall_ms: int, quality_ms: int, read_ms: int | None = None
    ) -> str | None:
        """Return the highest-priority input failure."""
        last = self.start_ms if self.last_ms is None else self.last_ms
        # A successful capture block is evidence of stream activity only.
        # Keep window timestamps separate for quality and model freshness.
        if read_ms is not None and read_ms <= t_ms:
            last = max(last, read_ms)
        if t_ms - last > stall_ms:
            return lost
        if self.bad_since_ms is not None and t_ms - self.bad_since_ms >= quality_ms:
            return self.bad_kind
        return None


class Watchdog:
    def __init__(self, t_ms: int) -> None:
        self.camera = SignalHealth(t_ms)
        self.microphone = SignalHealth(t_ms)
        self._latencies: deque[tuple[int, int]] = deque(maxlen=400)
        self._overloaded_since: int | None = None
        self._healthy_since: int | None = None
        self._last_throttle = t_ms
        self._last_recovery: int | None = None
        self._recovery_ms = 30_000
        self.throttle = 0

    def report_latency(self, t_ms: int, latency_ms: int) -> None:
        """Record elapsed milliseconds for one vision inference."""
        self._latencies.append((t_ms, latency_ms))

    def overload(self, t_ms: int, budget_ms: float) -> bool:
        """Return whether sustained overload raised the throttle one step.

        Sustained fast inference lowers it again. Each relapse soon after a
        recovery doubles the wait, so a marginal CPU doesn't toggle alerts.
        """
        while self._latencies and self._latencies[0][0] < t_ms - 5000:
            self._latencies.popleft()
        values = sorted(elapsed for _, elapsed in self._latencies)
        p95 = values[int(0.95 * (len(values) - 1))] if len(values) >= 4 else None
        if p95 is None or p95 > 0.8 * budget_ms:
            self._healthy_since = None
        elif self._healthy_since is None:
            self._healthy_since = t_ms
        if (
            self.throttle
            and self._healthy_since is not None
            and t_ms - max(self._last_throttle, self._healthy_since) >= self._recovery_ms
        ):
            self._last_throttle = self._last_recovery = t_ms
            self.throttle -= 1
        if p95 is None or p95 <= budget_ms:
            self._overloaded_since = None
            return False
        if self._overloaded_since is None:
            self._overloaded_since = t_ms
        if self.throttle < 3 and t_ms - max(self._last_throttle, self._overloaded_since) >= 5000:
            if self._last_recovery is not None and t_ms - self._last_recovery < 60_000:
                self._recovery_ms = min(2 * self._recovery_ms, 480_000)
            self._last_recovery = None
            self._last_throttle = t_ms
            self.throttle += 1
            return True
        return False


@dataclass
class RestartBudget:
    limit: int
    recent_ms: deque[int] = field(default_factory=deque)

    def allow(self, t_ms: int) -> bool:
        """Allow at most the configured restarts in any rolling minute."""
        while self.recent_ms and t_ms - self.recent_ms[0] >= 60_000:
            self.recent_ms.popleft()
        if len(self.recent_ms) >= self.limit:
            return False
        self.recent_ms.append(t_ms)
        return True


def worker_issue(component: str, key: str) -> HealthEvent:
    """Name a failing worker in an announcement event."""
    return HealthEvent(component, key, (("component", component),))
