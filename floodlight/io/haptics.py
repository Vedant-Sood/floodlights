"""Desktop adapter for future mobile haptics."""

import logging
from typing import Protocol


class HapticsOut(Protocol):
    def pulse(self, pattern: tuple[int, ...]) -> None:
        """Emit alternating on/off durations in milliseconds."""
        ...


class LoggingHaptics:
    def pulse(self, pattern: tuple[int, ...]) -> None:
        logging.getLogger("floodlight.haptics").debug("Pulse durations in ms: %s", pattern)
