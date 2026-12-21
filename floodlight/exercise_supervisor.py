"""Isolate an exercise so a stuck native worker cannot outlive the CLI."""

import json
import os
import signal
import subprocess
import sys
import tempfile
from contextlib import suppress
from pathlib import Path
from typing import Any

from floodlight.config import Settings
from floodlight.entry import worker_command

_SHUTDOWN_GRACE_SECONDS = 20


def _stop_tree(process: subprocess.Popen[bytes]) -> None:
    """Stop and reap the worker; on Windows ask the OS to stop its descendants too."""
    if sys.platform == "win32":
        with suppress(OSError, subprocess.SubprocessError):
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                check=False,
            )
        if process.poll() is None:
            process.kill()
    else:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
    process.wait()


def run_supervised(
    settings: Settings, seconds: float, *, repeats: bool, report: Path | None
) -> dict[str, Any]:
    """Run an exercise in a separate process and publish only its current staged report.

    The extra 20 seconds covers child startup, report writing and bounded shutdown.
    Process creation and OS-level termination remain subject to the OS.
    """
    with tempfile.TemporaryDirectory(prefix="floodlight-exercise-") as directory:
        staged = Path(directory) / "current.json"
        command = [*worker_command("exercise"), str(seconds), str(int(repeats)), str(staged)]
        options: dict[str, Any]
        if sys.platform == "win32":
            options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
        else:
            options = {"start_new_session": True}
        process = subprocess.Popen(command, stdin=subprocess.PIPE, **options)
        problem: str | None = None
        try:
            process.communicate(
                input=settings.model_dump_json().encode(), timeout=seconds + _SHUTDOWN_GRACE_SECONDS
            )
        except subprocess.TimeoutExpired:
            problem = "timeout"
            _stop_tree(process)
        except BaseException:
            _stop_tree(process)
            raise
        if process.returncode and problem is None:
            problem = "worker_exit"
            if sys.platform != "win32":
                # A failed leader may have left speech or setup children in its group.
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
        if not staged.is_file():
            if problem == "timeout":
                raise TimeoutError("Exercise worker timed out; no current report was produced.")
            raise RuntimeError("Exercise worker did not produce a current report.")
        try:
            outcome = json.loads(staged.read_text(encoding="utf-8"))
            if (
                not isinstance(outcome, dict)
                or outcome.get("status") not in {"completed", "degraded", "incomplete"}
                or not isinstance(outcome.get("aggregate"), dict)
                or not isinstance(outcome.get("duration_ms"), int)
            ):
                raise ValueError("Invalid exercise report")
        except (ValueError, OSError) as error:
            raise RuntimeError("Exercise worker produced an invalid current report.") from error
        if problem:
            outcome["status"] = "incomplete"
            outcome["supervisor"] = {"failure": problem, "worker_exit_code": process.returncode}
        if report is not None:
            from floodlight.exercise import write_report

            write_report(report, outcome)
        return outcome


def worker_main(args: list[str]) -> None:
    """Run the exercise with settings read from stdin, never from process arguments."""
    if len(args) != 3 or args[1] not in {"0", "1"}:
        raise SystemExit(2)
    try:
        seconds = float(args[0])
        if not 0 < seconds <= 3600:
            raise ValueError("Invalid duration")
        settings = Settings.model_validate_json(sys.stdin.buffer.read())
        from floodlight.io.offline import protect_offline_process

        protect_offline_process()
        from floodlight.exercise import exercise
        from floodlight.logging_setup import configure_logging

        configure_logging()
        exercise(
            settings,
            seconds,
            emit=lambda text: print(text, flush=True),
            repeats=args[1] == "1",
            report=Path(args[2]),
        )
    except Exception as error:
        print(f"Generated replay incomplete ({type(error).__name__}).", file=sys.stderr, flush=True)
        raise SystemExit(1) from error


if __name__ == "__main__":
    worker_main(sys.argv[1:])
