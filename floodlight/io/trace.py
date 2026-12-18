"""Bounded local pipeline timing with no sensor samples in reports."""

import math
from collections import defaultdict, deque
from dataclasses import dataclass
from threading import Lock


@dataclass(frozen=True, slots=True)
class Stages:
    capture_ms: int
    queued_ms: int
    started_ms: int
    completed_ms: int


class Timings:
    def __init__(self, capacity: int = 4096) -> None:
        self._capacity = capacity
        self._samples: dict[str, deque[int]] = defaultdict(lambda: deque(maxlen=self._capacity))
        self._counts: dict[str, int] = defaultdict(int)
        self._lock = Lock()

    def count(self, label: str) -> None:
        """Increment a timing-related diagnostic counter."""
        with self._lock:
            self._counts[label] += 1

    def record(self, label: str, elapsed_ms: int) -> None:
        """Retain a bounded window of monotonic durations."""
        with self._lock:
            self._samples[label].append(max(0, elapsed_ms))
            self._counts[label] += 1

    def stages(self, modality: str, stages: Stages) -> None:
        """Record queue residence, inference, and capture-to-result latency."""
        self.record(f"{modality}_queue_ms", stages.started_ms - stages.queued_ms)
        self.record(f"{modality}_inference_ms", stages.completed_ms - stages.started_ms)
        self.record(f"{modality}_result_age_ms", stages.completed_ms - stages.capture_ms)

    def summary(self) -> dict[str, object]:
        """Compute nearest-rank p50, p95 and p99 plus the recorded maximum."""
        with self._lock:
            metrics = {}
            for label, samples in self._samples.items():
                values = sorted(samples)
                metrics[label] = {
                    "sample_count": len(values),
                    "total_observations": self._counts[label],
                    **{
                        key: values[math.ceil(fraction * len(values)) - 1]
                        for key, fraction in (("p50", 0.50), ("p95", 0.95), ("p99", 0.99))
                    },
                    "max": values[-1],
                }
            return {"milliseconds": metrics, "counts": dict(self._counts)}
