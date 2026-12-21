"""A child crash or timeout must not make an old report look current and healthy."""

import io
import json
import sys
import time

import pytest

from floodlight.config import Audio, Settings
from floodlight.exercise_supervisor import run_supervised, worker_main


def _command(monkeypatch, script):
    monkeypatch.setattr(
        "floodlight.exercise_supervisor.worker_command", lambda role: [sys.executable, "-c", script]
    )


def test_crash_after_report_publishes_incomplete_current_evidence(tmp_path, monkeypatch):
    report = tmp_path / "result.json"
    report.write_text('{"old": true}', encoding="utf-8")
    staged = {"duration_ms": 100, "status": "completed", "aggregate": {}}
    script = (
        "import json,os,sys; sys.stdin.read(); "
        f"json.dump({staged!r}, open(sys.argv[-1], 'w')); "
        "os._exit(134)"
    )
    _command(monkeypatch, script)
    outcome = run_supervised(Settings(), 1, repeats=True, report=report)
    assert outcome["status"] == "incomplete"
    assert outcome["supervisor"]["failure"] == "worker_exit"
    assert outcome["supervisor"]["worker_exit_code"] == 134
    assert json.loads(report.read_text(encoding="utf-8")) == outcome


def test_timeout_preserves_old_report_and_stops_child(tmp_path, monkeypatch):
    report = tmp_path / "result.json"
    marker = tmp_path / "late"
    report.write_text('{"old": true}', encoding="utf-8")
    script = (
        "import pathlib,sys,time; sys.stdin.read(); time.sleep(2); "
        f"pathlib.Path({str(marker)!r}).touch()"
    )
    _command(monkeypatch, script)
    monkeypatch.setattr("floodlight.exercise_supervisor._SHUTDOWN_GRACE_SECONDS", 0.8)
    with pytest.raises(TimeoutError):
        run_supervised(Settings(), 0.2, repeats=True, report=report)
    assert report.read_text(encoding="utf-8") == '{"old": true}'
    time.sleep(1.2)
    assert not marker.exists()


def test_timeout_after_report_marks_it_incomplete(tmp_path, monkeypatch):
    staged = {"duration_ms": 1, "status": "completed", "aggregate": {}}
    script = (
        "import json,sys,time; sys.stdin.read(); "
        f"json.dump({staged!r}, open(sys.argv[-1], 'w')); "
        "time.sleep(3)"
    )
    _command(monkeypatch, script)
    monkeypatch.setattr("floodlight.exercise_supervisor._SHUTDOWN_GRACE_SECONDS", 1)
    report = tmp_path / "result.json"
    outcome = run_supervised(Settings(), 0.2, repeats=True, report=report)
    assert outcome["status"] == "incomplete"
    assert outcome["supervisor"]["failure"] == "timeout"
    assert json.loads(report.read_text(encoding="utf-8")) == outcome


def test_child_failure_without_report_preserves_old_result(tmp_path, monkeypatch):
    report = tmp_path / "result.json"
    report.write_text('{"old": true}', encoding="utf-8")
    _command(monkeypatch, "import sys; sys.stdin.read(); raise SystemExit(3)")
    with pytest.raises(RuntimeError, match="did not produce a current report"):
        run_supervised(Settings(), 1, repeats=False, report=report)
    assert report.read_text(encoding="utf-8") == '{"old": true}'


def test_worker_decodes_settings_as_utf8_independent_of_stdin_locale(tmp_path, monkeypatch):
    settings = Settings(audio=Audio(input="micrófono 東京"))
    stream = io.TextIOWrapper(io.BytesIO(settings.model_dump_json().encode()), encoding="cp1252")
    monkeypatch.setattr(sys, "stdin", stream)
    monkeypatch.setattr("floodlight.io.offline.protect_offline_process", lambda: None)
    monkeypatch.setattr("floodlight.logging_setup.configure_logging", lambda: None)
    received = []
    monkeypatch.setattr(
        "floodlight.exercise.exercise", lambda value, *args, **kwargs: received.append(value)
    )
    worker_main(["1", "1", str(tmp_path / "report.json")])
    assert received[0].audio.input == "micrófono 東京"
