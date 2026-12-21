import sys
import time
from pathlib import Path

import pytest

from floodlight.entry import main
from floodlight.exercise_setup import generate_bounded


def test_setup_uses_installed_worker_outside_checkout(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    video, audio = generate_bounded(tmp_path, 0.1, timeout_seconds=20)
    assert video.stat().st_size > 0
    assert audio.stat().st_size > 0


def test_setup_timeout_terminates_child_before_it_finishes(tmp_path, monkeypatch):
    started = tmp_path / "started"
    finished = tmp_path / "finished"
    script = (
        "import pathlib,time; "
        f"pathlib.Path({str(started)!r}).touch(); "
        "time.sleep(2); "
        f"pathlib.Path({str(finished)!r}).touch()"
    )
    monkeypatch.setattr(
        "floodlight.exercise_setup.worker_command", lambda role: [sys.executable, "-c", script]
    )
    with pytest.raises(TimeoutError, match="timed out"):
        generate_bounded(tmp_path, 0.1, timeout_seconds=1)
    assert started.exists()
    time.sleep(1.2)
    assert not finished.exists()


def test_setup_rejects_success_without_files(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "floodlight.exercise_setup.worker_command", lambda role: [sys.executable, "-c", "pass"]
    )
    with pytest.raises(RuntimeError, match="both replay files"):
        generate_bounded(tmp_path, 0.1, timeout_seconds=5)


def test_setup_reports_worker_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "floodlight.exercise_setup.worker_command",
        lambda role: [sys.executable, "-c", "raise SystemExit(7)"],
    )
    with pytest.raises(RuntimeError, match=r"exit 7"):
        generate_bounded(tmp_path, 0.1, timeout_seconds=5)


def test_frozen_setup_worker_dispatch(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(
        sys, "argv", [sys.executable, "--floodlight-worker", "exercise-setup", str(tmp_path), "1"]
    )
    calls: list[list[str]] = []
    monkeypatch.setattr("floodlight.exercise_setup.worker_main", lambda args: calls.append(args))
    main()
    assert calls == [[str(tmp_path), "1"]]


def test_setup_requires_positive_timeout(tmp_path: Path):
    with pytest.raises(TimeoutError):
        generate_bounded(tmp_path, 1, timeout_seconds=0)
