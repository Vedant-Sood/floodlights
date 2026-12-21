"""Start Floodlight or one of its two local pipe workers in an installed or frozen app."""

import sys
from typing import Literal


def worker_command(role: Literal["speech", "snapshot"]) -> list[str]:
    """Return a fixed worker entry point. Sensor content travels on stdin."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--floodlight-worker", role]
    module = "floodlight.io.tts_child" if role == "speech" else "floodlight.models.adapters.vlm"
    return [sys.executable, "-I", "-m", module]


def main() -> None:
    """Route only known workers in one-file builds, then dispatch the ordinary CLI."""
    if getattr(sys, "frozen", False) and sys.argv[1:2] == ["--floodlight-worker"]:
        role = sys.argv[2:3]
        if role == ["snapshot"] and len(sys.argv) == 3:
            from floodlight.models.adapters.vlm import main as snapshot

            snapshot()
            return
        if role == ["speech"] and len(sys.argv) == 8:
            from floodlight.io.tts_child import main as speech

            del sys.argv[1:3]
            speech()
            return
        raise SystemExit(2)

    from floodlight.cli import app

    app()
