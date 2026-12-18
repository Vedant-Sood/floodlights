"""Shared relative timebase for file-backed sources."""

import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from threading import Event
from typing import Protocol, TypeVar

from floodlight.core.types import Clock


class Timestamped(Protocol):
    @property
    def t_ms(self) -> int: ...


T = TypeVar("T", bound=Timestamped)


def monotonic_ms() -> int:
    """Return monotonic milliseconds."""
    return time.monotonic_ns() // 1_000_000


def merge_replays(*streams: Iterable[T]) -> Iterator[T]:
    """Interleave timestamped inputs in ascending relative milliseconds."""
    from heapq import merge

    return merge(*streams, key=lambda item: item.t_ms)


@dataclass(frozen=True)
class ReplayClock:
    start_ms: int
    clock: Clock

    def wait_until(self, relative_ms: int, stop: Event) -> bool:
        """Return false if stopped before a replay sample is due."""
        while not stop.is_set():
            delay_s = (self.start_ms + relative_ms - self.clock()) / 1000
            if delay_s <= 0:
                return True
            stop.wait(delay_s)
        return False
