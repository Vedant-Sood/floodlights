"""Provide 16 kHz mono audio windows from local input."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Generator, Iterable, Iterator
from contextlib import closing
from itertools import groupby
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


def _mono16(blocks: Iterable[NDArray[np.float32]], rate: int) -> Iterator[NDArray[np.float32]]:
    """Convert 100 ms blocks, retaining filter history across reads."""
    if rate == SAMPLE_RATE:
        yield from blocks
        return
    # Low-pass before decimation. A 2 ms group delay leaves the watchdog
    # cadence unchanged. Each read spans an integral number of output samples.
    half = rate // 500
    taps = np.sinc(np.arange(-half, half + 1) * 14400 / rate) * np.hamming(2 * half + 1)
    kernel = (taps / taps.sum()).astype(np.float32)
    history = np.zeros(2 * half, dtype=np.float32)
    positions = np.arange(SAMPLE_RATE // 10) * rate / SAMPLE_RATE
    grid = np.arange(rate // 10)
    for block in blocks:
        data = np.concatenate((history, block))
        history = data[-2 * half :].copy()
        filtered = np.convolve(data, kernel, mode="valid")
        yield np.interp(positions, grid, filtered).astype(np.float32)


def _downmix(samples: NDArray[np.float32]) -> NDArray[np.float32]:
    """Preserve the input when a stereo array presents opposite polarities."""
    if not np.isfinite(samples).all():
        raise OSError("Non-finite microphone data.")
    mono = np.mean(samples, axis=1, dtype=np.float32)
    if samples.shape[1] == 2:
        powers = np.mean(np.square(samples), axis=0)
        if np.mean(np.square(mono)) < 0.0625 * max(powers):
            return np.asarray(samples[:, int(np.argmax(powers))], dtype=np.float32)
    return np.asarray(mono, dtype=np.float32)


def microphone(
    device: int | str | None,
    clock: Clock,
    stop: Event,
    *,
    on_read: Callable[[int, int, int], None] | None = None,
    on_overflow: Callable[[], None] | None = None,
) -> Generator[AudioWindow, None, None]:
    """Yield live mono windows timestamped with the monotonic clock."""
    if isinstance(device, str) and device.partition(":")[0] == "pw-record":
        from floodlight.io.linux_mic import pipewire_blocks

        _, separator, name = device.partition(":")
        with closing(pipewire_blocks(stop, name if separator else None)) as source:

            def captured() -> Iterator[NDArray[np.float32]]:
                for block in source:
                    if on_read:
                        on_read(clock(), SAMPLE_RATE, 1)
                    yield block

            for _, sample in windows(captured()):
                yield AudioWindow(clock(), sample)
        return

    import sounddevice as sd

    def formats() -> Iterator[tuple[int, int]]:
        info = sd.query_devices(device, "input")
        native = int(info["default_samplerate"])
        for rate in dict.fromkeys((native, 48000, 44100, SAMPLE_RATE)):
            if not SAMPLE_RATE <= rate <= 192000 or rate % 10:
                continue
            yield rate, 1
            if info["max_input_channels"] >= 2:
                yield rate, 2

    def blocks(stream: sd.InputStream, rate: int) -> Iterator[tuple[int, NDArray[np.float32]]]:
        segment = 0
        recent: deque[bool] = deque(maxlen=20)
        while not stop.is_set():
            samples, overflowed = stream.read(rate // 10)
            recent.append(bool(overflowed))
            if overflowed:
                segment += 1
                if on_overflow:
                    on_overflow()
            # Restart on sustained loss. A single overflow does not tell us
            # how many samples were lost.
            if sum(recent) >= 10:
                raise OSError("Sustained microphone input overflow.")
            if on_read:
                on_read(clock(), rate, samples.shape[1])
            yield segment, _downmix(samples)

    for rate, channels in formats():
        try:
            stream = sd.InputStream(
                device=device,
                channels=channels,
                samplerate=rate,
                dtype="float32",
                blocksize=rate // 10,
            )
        except sd.PortAudioError as error:
            # Only retry paInvalidSampleRate and paInvalidChannelCount.
            if len(error.args) < 2 or error.args[1] not in (-9997, -9998):
                raise
            continue
        with stream as active:
            # PortAudio lost samples before the flagged read. Keep the stream
            # open, but restart both filter history and overlapping windows.
            for segment, group in groupby(blocks(active, rate), key=lambda item: item[0]):
                chunks = (samples for _, samples in group)
                for _, sample in windows(_mono16(chunks, rate)):
                    yield AudioWindow(clock(), sample, segment)
        return
    raise OSError("No supported microphone rate or channel count. Try another --mic input.")
