"""Diagnostic soak reports must include every generated replay cycle."""

from typer.testing import CliRunner

from floodlight.cli import app
from floodlight.exercise import _aggregate, _cycle_issues


def test_all_cycle_rate_uses_total_counts_and_time():
    # Last cycle alone is 9.9/s, but the first produced no fresh results.
    runs = [
        {
            "counts": {"vision_accepted": n},
            "estimated_replay_ms": 10_000,
            "issues": ["no_fresh_vision_results"] if n == 0 else [],
        }
        for n in (0, 35, 52, 54, 99)
    ]
    aggregate = _aggregate(runs)
    assert aggregate["unhealthy_cycles"] == [1]
    assert aggregate["accepted_vision_results"] == 240
    assert aggregate["estimated_replay_ms"] == 50_000
    assert aggregate["accepted_vision_results_per_second"] == 4.8
    assert _aggregate([])["accepted_vision_results_per_second"] is None


def test_cycle_flags_missing_modalities_and_shutdown():
    issues = _cycle_issues(
        {"vision_accepted": 2, "shutdown_stalls": 1}, depth_enabled=True, output_unavailable=True
    )
    assert issues == [
        "no_fresh_audio_results",
        "no_fresh_depth_results",
        "shutdown_stalls",
        "output_unavailable",
    ]
    assert (
        _cycle_issues(
            {"vision_accepted": 1, "audio_accepted": 1},
            depth_enabled=False,
            output_unavailable=False,
        )
        == []
    )
    assert _cycle_issues(
        {"vision_accepted": 1, "audio_accepted": 1, "vision_stale_or_reordered": 1},
        depth_enabled=False,
        output_unavailable=False,
    ) == ["vision_stale_or_reordered_results"]


def test_cli_reports_all_cycles_and_fails_for_degraded(monkeypatch, tmp_path):
    import floodlight.cli as cli
    import floodlight.exercise_supervisor as supervisor

    outcome = {
        "duration_ms": 50_000,
        "status": "degraded",
        "aggregate": {
            "cycle_count": 5,
            "unhealthy_cycles": [1],
            "accepted_vision_results": 240,
            "estimated_replay_ms": 50_000,
            "accepted_vision_results_per_second": 4.8,
        },
    }
    monkeypatch.setattr(cli, "protect_offline_process", lambda: None)
    monkeypatch.setattr(cli, "configure_logging", lambda: None)
    monkeypatch.setattr(cli, "_report_models", lambda _: True)
    monkeypatch.setattr(supervisor, "run_supervised", lambda *args, **kwargs: outcome)
    result = CliRunner().invoke(app, ["soak", "--report", str(tmp_path / "report.json")])
    assert result.exit_code == 1
    assert "unhealthy cycles [1]" in result.output
    assert "240 over 50000 ms" in result.output
    assert "4.8 results/s" in result.output
    assert "Saved degraded measurements" in result.output


def test_cli_identifies_old_report_when_setup_fails(monkeypatch, tmp_path):
    import floodlight.cli as cli
    import floodlight.exercise_supervisor as supervisor

    report = tmp_path / "report.json"
    report.write_text('{"old": true}', encoding="utf-8")
    monkeypatch.setattr(cli, "protect_offline_process", lambda: None)
    monkeypatch.setattr(cli, "configure_logging", lambda: None)
    monkeypatch.setattr(cli, "_report_models", lambda _: True)

    def fail(*args, **kwargs):
        raise TimeoutError("setup")

    monkeypatch.setattr(supervisor, "run_supervised", fail)
    result = CliRunner().invoke(app, ["soak", "--report", str(report)])
    assert result.exit_code == 1
    assert "No current report saved" in result.output
    assert "earlier run" in result.output
    assert report.read_text(encoding="utf-8") == '{"old": true}'


def test_stalled_cycle_stops_repeats_and_writes_incomplete_report(monkeypatch, tmp_path):
    import json

    import floodlight.exercise as exercise
    from floodlight.config import Settings

    clock = [0]
    calls = []

    def generate(directory, seconds, *, timeout_seconds):
        video, audio = directory / "demo.avi", directory / "demo.wav"
        video.write_bytes(b"video")
        audio.write_bytes(b"audio")
        return video, audio

    class Info:
        def __init__(self, settings):
            pass

        def loaded(self, *args):
            pass

        def metadata(self):
            return {}

    class Output:
        unavailable = False

        def __init__(self, *args):
            pass

    class Pipeline:
        def __init__(self, *args, **kwargs):
            calls.append(1)
            self.timings = self

        async def run(self, remaining):
            clock[0] += 1000

        def summary(self):
            return {
                "counts": {"captured_frames": 10, "vision_accepted": 2, "shutdown_stalls": 1},
                "milliseconds": {},
            }

    monkeypatch.setattr(exercise, "generate_bounded", generate)
    monkeypatch.setattr(exercise, "monotonic_ms", lambda: clock[0])
    monkeypatch.setattr(exercise, "RunInfo", Info)
    monkeypatch.setattr(exercise, "AudioOut", Output)
    monkeypatch.setattr(exercise, "DesktopPipeline", Pipeline)
    monkeypatch.setattr(exercise, "model_processors", lambda *args, **kwargs: None)
    report = tmp_path / "current.json"
    outcome = exercise.exercise(Settings(), 20, emit=lambda _: None, repeats=True, report=report)
    assert len(calls) == 1
    assert outcome["status"] == "incomplete"
    assert "shutdown_stalls" in outcome["runs"][0]["issues"]
    assert json.loads(report.read_text(encoding="utf-8"))["status"] == "incomplete"
