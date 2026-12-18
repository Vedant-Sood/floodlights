"""Provide 16 kHz mono audio windows from local input."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from pathlib import Path
from threading import Event

import numpy as np
import soundfile as sf
from numpy.typing import NDArray

from floodlight.core.types import AudioWindow, Clock
from floodlight.io.replay import ReplayClock

SAMPLE_RATE = 16_000
WINDOW = 15_360
HOP = WINDOW // 2


def windows(samples: Iterable[NDArray[np.float32]]) -> Iterator[tuple[int, NDArray[np.float32]]]:
    """Yield overlapping windows with timestamps at the end of each window."""
    pending = np.empty(0, dtype=np.float32)
    offset = 0
    for chunk in samples:
        pending = np.concatenate((pending, chunk))
        while pending.size >= WINDOW:
            yield (offset + WINDOW) * 1000 // SAMPLE_RATE, pending[:WINDOW].copy()
            pending = pending[HOP:]
            offset += HOP


def _wav_blocks(path: Path) -> Iterator[NDArray[np.float32]]:
    with sf.SoundFile(path) as file:
        if file.samplerate != SAMPLE_RATE:
            raise ValueError("WAV replay requires 16 kHz audio.")
        for data in file.blocks(blocksize=HOP, dtype="float32", always_2d=True):
            yield data.mean(axis=1, dtype=np.float32)


def wav(path: Path, stop: Event, replay: ReplayClock | None = None) -> Iterator[AudioWindow]:
    """Yield mono WAV windows aligned to the shared replay start."""
    for t_ms, sample in windows(_wav_blocks(path)):
        if stop.is_set() or (replay is not None and not replay.wait_until(t_ms, stop)):
            return
        yield AudioWindow(t_ms + (replay.start_ms if replay else 0), sample)


def microphone(device: int | str | None, clock: Clock, stop: Event) -> Iterator[AudioWindow]:
    """Yield live mono windows timestamped with the monotonic clock."""

    import sounddevice as sd

    def blocks(stream: sd.InputStream) -> Iterator[NDArray[np.float32]]:
        # Short reads let the watchdog distinguish capture from inference stalls.
        while not stop.is_set():
            samples, overflowed = stream.read(1600)
            if overflowed:
                raise OSError("Microphone input overflow.")
            yield np.asarray(samples[:, 0], dtype=np.float32)

    with sd.InputStream(
        device=device, channels=1, samplerate=SAMPLE_RATE, dtype="float32", blocksize=1600
    ) as stream:
        for _, sample in windows(blocks(stream)):
            yield AudioWindow(clock(), sample)
