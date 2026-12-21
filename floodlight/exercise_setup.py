"""Bound synthetic exercise media generation in a disposable process."""

import math
import subprocess
import sys
from pathlib import Path

from floodlight.entry import worker_command


def generate_bounded(
    directory: Path, seconds: float, *, timeout_seconds: float
) -> tuple[Path, Path]:
    """Generate the replay inputs, terminating and reaping the child on timeout.

    The caller owns the temporary directory, and must discard it after failure.
    Process creation itself is subject to the operating system's behavior.
    """
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("Exercise media duration must be positive and finite.")
    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise TimeoutError("Exercise media setup timed out before it could start.")
    command = [*worker_command("exercise-setup"), str(directory), str(seconds)]
    try:
        result = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        # subprocess.run kills and waits for its child before raising TimeoutExpired.
        raise TimeoutError("Exercise media setup timed out; its process was stopped.") from error
    if result.returncode:
        raise RuntimeError(f"Exercise media setup failed (exit {result.returncode}).")
    video, audio = directory / "demo.avi", directory / "demo.wav"
    if not video.is_file() or not audio.is_file():
        raise RuntimeError("Exercise media setup did not produce both replay files.")
    return video, audio


def worker_main(args: list[str]) -> None:
    """Run only the fixed generated-input task in the child process."""
    if len(args) != 2:
        raise SystemExit(2)
    directory = Path(args[0])
    try:
        seconds = float(args[1])
    except ValueError as error:
        raise SystemExit(2) from error
    if not directory.is_dir() or not math.isfinite(seconds) or seconds <= 0:
        raise SystemExit(2)
    from floodlight.demo import generate

    generate(directory, seconds)


if __name__ == "__main__":
    worker_main(sys.argv[1:])
