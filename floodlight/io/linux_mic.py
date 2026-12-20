"""Explicit Linux desktop microphone via the local PipeWire command line."""

import json
import os
import re
import select
import subprocess
import sys
import time
from collections.abc import Generator
from dataclasses import dataclass
from threading import Event

import numpy as np
from numpy.typing import NDArray

# Raw output is required. Otherwise pw-record may prepend a container header.
_RATE = 16_000
_BYTES = (_RATE // 10) * 2


@dataclass(frozen=True)
class Source:
    name: str
    description: str
    internal: bool


def sources() -> list[Source]:
    """Enumerate local PipeWire sources without opening any recording stream."""
    if not sys.platform.startswith("linux"):
        raise OSError("PipeWire capture requires Linux.")
    data = subprocess.run(
        ["pw-dump"],
        capture_output=True,
        stdin=subprocess.DEVNULL,
        timeout=2,
        check=True,
    )
    result = []
    for node in json.loads(data.stdout):
        if node.get("type") != "PipeWire:Interface:Node":
            continue
        props = (node.get("info") or {}).get("props", {})
        name = props.get("node.name", "")
        if props.get("media.class") != "Audio/Source" or not re.fullmatch(r"[\w.:-]+", name):
            continue
        label = str(props.get("node.description") or props.get("node.nick") or name)
        label = "".join(c for c in label if c.isprintable())[:160]
        text = (label + " " + name).casefold()
        hints = ("digital mic", "internal mic", "built-in mic", "dmic")
        internal = (
            name.startswith("alsa_input.")
            and not any(word in text for word in ("usb", "headset", "bluetooth", "monitor"))
            and any(word in text for word in hints)
        )
        result.append(Source(name, label, internal))
    return result


def target_args(target: str | None) -> list[str]:
    if target is None:
        return []
    matches = [s for s in sources() if (s.internal if target == "built-in" else s.name == target)]
    if len(matches) != 1:
        raise OSError("Input missing or ambiguous. Run floodlight mic-list.")
    return [
        f"--target={matches[0].name}",
        "--properties={ node.dont-fallback = true node.dont-reconnect = true }",
    ]


def pipewire_blocks(
    stop: Event, target: str | None = None
) -> Generator[NDArray[np.float32], None, None]:
    """Read 100 ms mono blocks without opening a file or invoking a shell."""
    if not sys.platform.startswith("linux"):
        raise OSError("PipeWire capture requires Linux.")
    process = subprocess.Popen(
        [
            "pw-record",
            "--raw",
            "--rate=16000",
            "--channels=1",
            "--format=s16",
            *target_args(target),
            "-",
        ],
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
