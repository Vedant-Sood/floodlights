"""Explicit Linux desktop microphone via the local PipeWire command line."""

import os
import select
import subprocess
import sys
import time
from collections.abc import Generator
from threading import Event

import numpy as np
from numpy.typing import NDArray

# Raw output is required. Otherwise pw-record may prepend a container header.
_RATE = 16_000
_BYTES = (_RATE // 10) * 2


def pipewire_blocks(stop: Event) -> Generator[NDArray[np.float32], None, None]:
    """Read 100 ms mono blocks without opening a file or invoking a shell."""
    if not sys.platform.startswith("linux"):
        raise OSError("PipeWire capture requires Linux.")
    process = subprocess.Popen(
        ["pw-record", "--raw", "--rate=16000", "--channels=1", "--format=s16", "-"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=0,
    )
    assert process.stdout is not None
    try:
        fd = process.stdout.fileno()
        block = bytearray()
        deadline = time.monotonic() + 2
        while not stop.is_set():
            if time.monotonic() >= deadline:
                raise TimeoutError("PipeWire capture stalled.")
            if not select.select([fd], [], [], 0.05)[0]:
                continue
            chunk = os.read(fd, _BYTES - len(block))
            if not chunk:
                raise OSError("PipeWire capture ended.")
            block.extend(chunk)
            if len(block) == _BYTES:
                samples = np.frombuffer(block, dtype=np.int16).astype(np.float32)
                block.clear()
                deadline = time.monotonic() + 1
                samples *= np.float32(1 / 32768)
                yield samples
    finally:
        process.stdout.close()
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=0.25)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=0.5)
