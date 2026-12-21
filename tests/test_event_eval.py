import json
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from floodlight.cli import app
from floodlight.core.types import Announcement, HazardKind, Severity
from floodlight.event_eval import Dispatch, Label, Measurements
from floodlight.replay_eval import Recorder, read_scenarios


def event(start, end, severity="WARNING", **kwargs):
    return Label(t_start_ms=start, t_end_ms=end, severity_min=severity, kind="obstacle", **kwargs)


def alert(when, severity=Severity.WARNING, **kwargs):
    return Dispatch(HazardKind.OBSTACLE, severity, when, when - 5, **kwargs)


def test_one_dispatch_cannot_cover_two_events():
    m = Measurements()
    m.add([event(0, 900), event(0, 500, "CRITICAL")], [alert(100, Severity.CRITICAL)], 1000)
    row = m.report()["per_kind"]["obstacle"]
    assert (row["matched"], row["missed"], row["missed_critical"]) == (1, 1, 0)
    assert row["recall"] == 0.5 and row["precision"] == 1


def test_matching_reassigns_when_necessary_and_counts_duplicates():
    m = Measurements()
    # The critical dispatch can match both labels. Only the first can use a warning.
    m.add(
        [event(0, 400), event(0, 500, "CRITICAL")],
        [alert(100, Severity.CRITICAL), alert(200), alert(300)],
        1000,
    )
    row = m.report()["per_kind"]["obstacle"]
    assert row["matched"] == 2 and row["duplicates"] == 1
    assert row["false_alerts"] == 1
    assert row["precision"] == pytest.approx(2 / 3)


def test_grace_is_late_and_beyond_grace_is_a_miss():
    m = Measurements()
    m.add(
        [event(50, 100, "CRITICAL", closest_ms=350), event(900, 1000, "CRITICAL")],
        [alert(600, Severity.CRITICAL), alert(1501, Severity.CRITICAL)],
        2000,
    )
    row = m.report()["per_kind"]["obstacle"]
    assert row["late"] == row["missed_critical"] == row["late_critical"] == 1
    assert row["timely_recall"] == 0 and row["recall"] == 0.5
    assert row["lead_ms"]["p50"] == -250 and row["onset_to_dispatch_ms"]["p95"] == 550


def test_wrong_severity_kind_and_pre_event_capture_do_not_match():
    m = Measurements()
    m.add(
        [event(100, 600, "CRITICAL")],
        [
            alert(101, Severity.CRITICAL),
            alert(200),
            Dispatch(HazardKind.HORN, Severity.WARNING, 120, 110),
        ],
        1000,
    )
    results = m.report()
    row = results["per_kind"]["obstacle"]
    assert row["missed_critical"] == 1 and row["below_minimum"] == 1
    assert results["per_kind"]["horn"]["recall"] is None
    assert results["false_alerts_per_minute"] == 180


def test_no_match_across_scenarios_and_unknown_values_are_omitted():
    m = Measurements()
    m.add([event(0, 200, bearing_deg=15, distance_m=2)], [], 1000)
    m.add([], [alert(100)], 1000)
    m.add([event(0, 500, bearing_deg=-179, distance_m=2)], [alert(350, bearing_deg=179)], 1000)
    results = m.report()
    row = results["per_kind"]["obstacle"]
    assert row["matched"] == 1 and row["missed"] == 1
    assert row["mean_absolute_bearing_error_deg"] == 2
    assert row["mean_absolute_distance_error_m"] is None
    assert results["negative_false_alerts_per_minute"] == 60


def test_dispatch_uses_structured_kind_and_relative_times_without_speech():
    recorder = Recorder()
    recorder.start(
        Announcement("startup", Severity.INFO, None, None, "first-run", False, 3000), 1000
    )
    recorder.start(
        Announcement("test", Severity.WARNING, None, None, "health:camera", True, 3000), 1100
    )
    recorder.start(
        Announcement(
            "private",
            Severity.WARNING,
            None,
            None,
            "any",
            True,
            3000,
            1200,
            3.1,
            hazard_kind=HazardKind.HORN,
        ),
        1600,
    )
    assert recorder.alerts == [Dispatch(HazardKind.HORN, Severity.WARNING, 600, 200)]
    assert recorder.health == {"camera"} and recorder.severity is None


@pytest.mark.parametrize(
    "extra", [{"bogus": 3}, {"bearing_deg": np.nan}, {"distance_m": -1}, {"closest_ms": -1}]
)
def test_invalid_labels_are_rejected(extra):
    with pytest.raises(ValueError):
        event(0, 400, **extra)
    for start, end, level in [(1, 0, "WARNING"), (True, 5, "WARNING"), (0, 4, "invalid")]:
        with pytest.raises(ValueError):
            event(start, end, level)


def test_generated_scenarios_have_labelled_and_negative_inputs(tmp_path):
    from floodlight.demo import generate_scenarios

    generate_scenarios(tmp_path)
    records = read_scenarios(tmp_path)
    assert any(s.labels for s in records) and any(not s.labels for s in records)
    assert {s.audio is None for s in records} == {True, False}
    assert all(s.duration_ms > 0 for s in records)
    assert all(len(s.digest) == 64 for s in records)


def test_bad_scenarios_fail_without_recordings_or_devices(tmp_path, monkeypatch):
    monkeypatch.setattr("floodlight.cli.protect_offline_process", lambda: None)
    report = tmp_path / "report.json"
    result = CliRunner().invoke(app, ["eval", str(tmp_path), "--report", str(report)])
    assert result.exit_code != 0 and not report.exists()
    path = tmp_path / "private-scenario"
    path.mkdir()
    (path / "labels.json").write_text(json.dumps([]))
    with pytest.raises(ValueError):
        read_scenarios(tmp_path)


def test_missing_audio_never_requests_a_live_microphone(tmp_path):
    from floodlight.demo import generate_scenarios

    generate_scenarios(tmp_path)
    quiet = next(s for s in read_scenarios(tmp_path) if not s.audio)
    assert quiet.inputs.no_mic and isinstance(quiet.inputs.video, Path)
    assert quiet.inputs.audio is None


def test_degraded_negative_is_not_evidence_of_a_clean_run():
    m = Measurements()
    m.add([], [], 30000, degraded=True)
    results = m.report()
    assert results["negative_false_alerts_per_minute"] is None
    assert results["timely_critical_recall"] is None


def test_reassign_overlapping_events_without_sacrificing_earlier_matches():
    from floodlight.event_eval import match

    # Earliest deadline initially gets the first dispatch. A later, stricter
    # onset needs that dispatch and leaves the earlier label its alternative.
    labels = [event(0, 110), event(40, 120)]
    alerts = [alert(50), Dispatch(HazardKind.OBSTACLE, Severity.WARNING, 90, 17)]
    assert match(labels, alerts) == {0: 1, 1: 0}
    # A timely observation outranks a different event's grace match.
    assert match([event(0, 40), event(25, 120)], [alert(50)]) == {1: 0}


def test_reject_duplicate_media_even_if_labels_changed(tmp_path):
    import shutil

    from floodlight.demo import generate_scenarios

    generate_scenarios(tmp_path)
    shutil.copytree(tmp_path / "chair", tmp_path / "duplicate")
    (tmp_path / "duplicate" / "labels.json").write_text("[]")
    with pytest.raises(ValueError, match="Duplicate"):
        read_scenarios(tmp_path)


def test_incomplete_report_never_overwrites_previous_result(tmp_path):
    from floodlight.exercise import write_report

    path = tmp_path / "result.json"
    path.write_text("earlier")
    with pytest.raises(ValueError):
        write_report(path, {"bad": float("nan")})
    assert path.read_text() == "earlier" and list(tmp_path.iterdir()) == [path]


def test_evaluation_rejects_missing_models_without_opening_hardware(tmp_path, monkeypatch):
    from floodlight.config import Settings
    from floodlight.demo import generate_scenarios
    from floodlight.replay_eval import evaluate

    data = tmp_path / "scenarios"
    generate_scenarios(data)
    monkeypatch.setattr("floodlight.replay_eval.model_cache", lambda: tmp_path)
    monkeypatch.setattr(
        "floodlight.replay_eval.model_processors",
        lambda *a, **kw: pytest.fail("Unexpected session"),
    )
    report = tmp_path / "report.json"
    with pytest.raises(FileNotFoundError):
        evaluate(Settings(), data, report, 60, generated=False)
    assert not report.exists()


def test_cli_evaluation_rejects_ambiguous_inputs(tmp_path):
    for options in ([], [str(tmp_path), "--generated"]):
        result = CliRunner().invoke(app, ["eval", *options])
        assert result.exit_code == 2 and "exactly one" in result.output


def test_invalid_private_labels_are_not_echoed(tmp_path, monkeypatch):
    monkeypatch.setattr("floodlight.cli.protect_offline_process", lambda: None)
    root = tmp_path / "private-root"
    folder = root / "private-name"
    folder.mkdir(parents=True)
    (folder / "video.mp4").write_bytes(b"")
    (folder / "labels.json").write_text('[{"kind": "private-text"}]')
    result = CliRunner().invoke(app, ["eval", str(root), "--report", str(tmp_path / "output.json")])
    assert result.exit_code == 1 and "Invalid labels" in result.output
    assert "private-" not in result.output and not (tmp_path / "output.json").exists()


def test_metric_error_requires_metric_distance():
    from floodlight.core.phrasing import Phraser
    from floodlight.core.types import Hazard
    from floodlight.messages import messages

    event_data = Hazard(
        HazardKind.OBSTACLE,
        Severity.WARNING,
        12,
        1.25,
        None,
        0.8,
        "vision",
        1,
        1050,
        metric_distance=True,
    )
    rec = Recorder()
    rec.start(Announcement("replay", Severity.INFO, None, None, "first-run", False, 1100), 1000)
    rec.start(Phraser(messages()).announcement(event_data), 1150)
    m = Measurements()
    m.add([event(0, 500, distance_m=1)], rec.alerts, 1000)
    assert m.report()["per_kind"]["obstacle"]["mean_absolute_distance_error_m"] == 0.25


def test_cli_eval_reports_no_critical_labels_without_implying_perfect_recall(tmp_path, monkeypatch):
    monkeypatch.setattr("floodlight.cli.protect_offline_process", lambda: None)
    result_data = {"scenarios": 1, "degraded_scenarios": 1, "scores": Measurements().report()}
    monkeypatch.setattr("floodlight.replay_eval.evaluate", lambda *a, **kw: result_data)
    result = CliRunner().invoke(app, ["eval", str(tmp_path)])
    assert result.exit_code == 0
    assert "Critical recall was not evaluated" in result.output and "1 degraded" in result.output
