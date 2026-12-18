"""Thread-safe producer/consumer buffer with bounded memory."""

from collections import deque
from threading import Lock
from typing import Generic, TypeVar

T = TypeVar("T")


class LatestBuffer(Generic[T]):
    def __init__(self, capacity: int = 2) -> None:
        if capacity < 1:
            raise ValueError("Buffer capacity must be positive.")
        self._items: deque[T] = deque(maxlen=capacity)
        self._lock = Lock()

    def put(self, item: T) -> bool:
        """Add an item, dropping the oldest when full."""
        with self._lock:
            full = len(self._items) == self._items.maxlen
            self._items.append(item)
            return full

    def take_latest(self) -> T | None:
        """Return the newest item and discard older ones atomically."""
        with self._lock:
            if not self._items:
                return None
            newest = self._items.pop()
            self._items.clear()
            return newest

    def drain(self) -> list[T]:
        """Return the retained items in producer order."""
        with self._lock:
            items = list(self._items)
            self._items.clear()
            return items
