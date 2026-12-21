"""Start Floodlight or a local worker in an installed or frozen app."""

import sys
from typing import Literal


def worker_command(role: Literal["speech", "snapshot", "exercise-setup", "exercise"]) -> list[str]:
    """Return a fixed worker entry point. Sensor content travels on stdin."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--floodlight-worker", role]
    module = {
        "speech": "floodlight.io.tts_child",
        "snapshot": "floodlight.models.adapters.vlm",
        "exercise-setup": "floodlight.exercise_setup",
        "exercise": "floodlight.exercise_supervisor",
    }[role]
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
        if role == ["exercise-setup"] and len(sys.argv) == 5:
            from floodlight.exercise_setup import worker_main

            worker_main(sys.argv[3:])
            return
        if role == ["exercise"] and len(sys.argv) == 6:
            from floodlight.exercise_supervisor import worker_main

            worker_main(sys.argv[3:])
            return
        raise SystemExit(2)

    from floodlight.cli import app

    app()
