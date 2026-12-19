from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from floodlight.core.calibration import CameraCalibration, estimate_distance
from floodlight.core.fusion import fuse
from floodlight.core.hazards.audio import AudioHazards, loudness_db
from floodlight.core.hazards.terrain import TerrainHazards, TerrainRules
from floodlight.core.hazards.vision import (
    VisionHazards,
    VisionRules,
    closing_course,
    collision_time_s,
    signal_color,
)
from floodlight.core.types import Detection, Frame, Hazard, HazardKind, Severity
from floodlight.workers.vision import VisionWorker


def _run_scenario(label, boxes, *, pitch_deg=0):
    image = np.random.default_rng(21).integers(0, 255, (360, 640, 3), dtype=np.uint8)
    worker = VisionWorker(
        VisionSequence(label, boxes), VisionHazards(VisionRules(pitch_deg=pitch_deg), {})
    )
    return [
        hazard
        for index in range(len(boxes))
        for hazard in worker.process(Frame(index * 100, image, "test"))[0]
    ]


class VisionSequence:
    def __init__(self, label, boxes):
        self.label = label
        self.boxes = boxes

    def __call__(self, frame):
        return [Detection(self.label, 0.92, box) for box in self.boxes[frame.t_ms // 100]]


def test_approaching_and_passing_car():
    approaching = [[]] + [
        [(0.41 - i * 0.025, 0.45 - i * 0.025, 0.59 + i * 0.025, 0.63 + i * 0.025)] for i in range(7)
    ]
    hazards = _run_scenario("car", approaching)
    assert any(
        h.kind == HazardKind.VEHICLE_APPROACHING and h.severity == Severity.CRITICAL
        for h in hazards
    )
    passing = [[(0.05 + i * 0.02, 0.35, 0.23 + i * 0.02, 0.65)] for i in range(7)]
    assert _run_scenario("car", passing) == []


def test_obstacle_and_stationary_crowd():
    obstacles = [[(0.39, 0.3, 0.54, 0.91)]] * 3
    assert any(
        h.kind == HazardKind.OBSTACLE
        for h in _run_scenario("fire hydrant", obstacles, pitch_deg=10)
    )
    crowd = [[(0.35, 0.15, 0.46, 0.8), (0.51, 0.13, 0.62, 0.84)]] * 7
    assert _run_scenario("person", crowd) == []


def test_ttc_and_distance_math():
    assert collision_time_s(
        [(i * 100, (0.1, 0, 0.3, 0.1 + i * 0.02)) for i in range(5)]
    ) == pytest.approx(0.9)
    approximate = CameraCalibration.approximate(640, 360, 70, 1.2, 10, "test")
    distance = estimate_distance((0.35, 0.2, 0.65, 0.8), approximate, (1.1, 2.0), 50, stable=True)
    assert distance.quality == "approximate"
    assert distance.lower_m < distance.distance_m < distance.upper_m
    assert not estimate_distance(
        (0.35, 0.2, 0.65, 1.0), approximate, (1.1, 2.0), 50, stable=True
    ).valid
    calibrated = replace(approximate, quality="calibrated", flat_ground_confirmed=True)
    assert estimate_distance((0.4, 0.3, 0.6, 0.82), calibrated, None, 50, stable=True).valid
    assert not estimate_distance((0.4, 0.3, 0.6, 0.82), calibrated, None, 50, stable=False).valid
    assert not calibrated.matches(320, 180, "test", 1.2, 10, 0)


def test_signal_color_is_diagnostic_only():
    red = np.broadcast_to(np.asarray([2, 255, 255], dtype=np.uint8), (8, 8, 3))
    assert signal_color(red) == "red"
    assert signal_color(np.zeros_like(red)) == "unknown"
    image = np.zeros((60, 80, 3), dtype=np.uint8)
    image[:, :, 1] = 255
    boxes = [[(0.1, 0.1, 0.3, 0.35)]] * 4
    worker = VisionWorker(VisionSequence("traffic light", boxes), VisionHazards(VisionRules(), {}))
    results = [worker.process(Frame(t * 100, image, "test"))[0] for t in range(4)]
    assert results == [[], [], [], []]


@pytest.mark.parametrize(
    "kind", ["flat", "wall", "drop", "stairs_up", "stairs_down", "head", "blob"]
)
def test_synthetic_terrain(kind):
    depth = np.full((60, 100), 0.1, dtype=np.float32)
    expected = None
    if kind == "wall":
        depth.fill(0.3)
    if kind == "drop":
        depth[30:44] = 0.75
        expected = HazardKind.DROP_OFF
    if kind == "stairs_up":
        depth[35:42], depth[42:49], depth[49:] = 0.33, 0.62, 0.99
        expected = HazardKind.STAIRS_UP
    if kind == "stairs_down":
        depth[:35], depth[35:42], depth[42:49] = 0.99, 0.62, 0.33
        expected = HazardKind.STAIRS_DOWN
    if kind == "head":
        depth[7:20, 39:61] = 0.99
        expected = HazardKind.HEAD_HEIGHT
    if kind == "blob":
        depth[31:43, 39:61] = 0.99
        expected = HazardKind.OBSTACLE
    terrain = TerrainHazards(TerrainRules())
    assert not terrain.evaluate(depth, (), 0)
    assert not terrain.evaluate(depth, (), 200)
    final = terrain.evaluate(depth, (), 400)
    assert {h.kind for h in final} == ({expected} if expected else set())


def test_audio_two_of_three_and_approach():
    audio = AudioHazards(0.4, indoors=True)
    tone = np.sin(np.arange(15360, dtype=np.float32) * np.float32(0.1))
    assert loudness_db(tone * 0.25) - loudness_db(tone * 0.1) > 6
    assert audio.evaluate([("Fire alarm", 0.8)], tone, 0) == []
    assert audio.evaluate([], tone, 480) == []
    alert = audio.evaluate([("Fire alarm", 0.8)], tone, 960)[0]
    assert (alert.kind, alert.severity, alert.bearing_deg) == (
        HazardKind.ALARM,
        Severity.CRITICAL,
        None,
    )
    audio = AudioHazards(0.4)
    for index in range(4):
        assert not audio.evaluate([("Engine", 0.8)], tone * 0.05, index * 480)
    assert audio.evaluate([("Engine", 0.8)], tone * 0.2, 1920)[0].kind == (
        HazardKind.ENGINE_INTENSIFYING
    )


def test_fusion_escalation_and_audio_loss():
    track = Hazard(HazardKind.VEHICLE_NEAR, Severity.WARNING, 0, 3, 4, 0.8, "vision", 4, 100)
    horn = Hazard(HazardKind.HORN, Severity.WARNING, None, None, None, 0.9, "audio", None, 1500)
    assert fuse(track, []).severity == Severity.WARNING
    mono = replace(horn, t_ms=400)
    assert fuse(track, [mono], plausible_tracks=1) == track
    direction = replace(horn, t_ms=400, bearing_deg=6)
    assert fuse(track, [direction], plausible_tracks=1).severity == Severity.CRITICAL
    assert fuse(track, [direction], plausible_tracks=1).source == "fused"
    assert fuse(track, [direction], plausible_tracks=2) == track
    assert fuse(track, [replace(direction, bearing_deg=160)], plausible_tracks=1) == track
    assert fuse(track, [replace(direction, t_ms=1000)], plausible_tracks=1) == track


def test_motion_requires_stable_camera_and_predicted_path():
    reversing = [
        (100 * i, (0.42 - 0.024 * i, 0.45 - 0.024 * i, 0.58 + 0.024 * i, 0.61 + 0.024 * i))
        for i in range(6)
    ]
    rules = VisionRules()
    assert closing_course(reversing, rules, camera_stable=True) is not None
    assert closing_course(reversing, rules, camera_stable=False) is None
    crossing = [
        (stamp, (x1 + i * 0.035, y1, x2 + i * 0.035, y2))
        for i, (stamp, (x1, y1, x2, y2)) in enumerate(reversing)
    ]
    assert closing_course(crossing, rules, camera_stable=True) is None
    temporary_occlusion = [
        (stamp + (400 if i >= 3 else 0), box) for i, (stamp, box) in enumerate(reversing)
    ]
    assert closing_course(temporary_occlusion, rules, camera_stable=True) is None


def test_transient_horn_has_no_bearing_and_no_vehicle_assignment():
    pcm = np.ones(15360, dtype=np.float32) / 10
    engine = AudioHazards(0.35)
    alerts = engine.evaluate(
        [("Vehicle horn, car horn, honking", 0.89), ("Wind", 0.99), ("Speech", 0.7)], pcm, 960
    )
    assert [(alert.kind, alert.bearing_deg) for alert in alerts] == [(HazardKind.HORN, None)]


def test_current_audio_evidence_required_even_at_threshold_extremes():
    pcm = np.ones(15360, dtype=np.float32) / 10
    engine = AudioHazards(0.95)
    assert not engine.evaluate([("Honk", 0.85)], pcm, 0)
    assert engine.evaluate([("Honk", 0.96)], pcm, 480)[0].kind == HazardKind.HORN
    engine = AudioHazards(0)
    assert not engine.evaluate([], pcm, 0)
    assert not engine.evaluate([], pcm, 480)
    engine = AudioHazards(0.35)
    assert not engine.evaluate([("Siren", 0.8)], pcm, 0)
    assert not engine.evaluate([("Siren", 0.8)], pcm, 0)
    assert engine.evaluate([("Siren", 0.8)], pcm, 480)
    assert not engine.evaluate([], pcm, 960)


def test_clipped_detection_does_not_support_metric_ground_estimate():
    profile = replace(
        CameraCalibration.approximate(640, 360, 70, 1.2, 20, "test"),
        quality="calibrated",
        flat_ground_confirmed=True,
    )
    estimate = estimate_distance((0, 0.3, 0.6, 0.9), profile, (1, 2), 100, stable=True)
    assert not estimate.valid


def test_signal_diagnostics_never_announce_color(caplog):
    import logging

    image = np.full((60, 80, 3), [0, 255, 0], dtype=np.uint8)
    boxes = [[(0.3, 0.1, 0.7, 0.97)]] * 4
    worker = VisionWorker(
        VisionSequence("traffic light", boxes), VisionHazards(VisionRules(), {}), diagnostics=True
    )
    with caplog.at_level(logging.INFO, logger="floodlight.vision"):
        for i in range(4):
            assert not worker.process(Frame(i * 100, image, "test"))[0]
    assert "color candidate: green" in caplog.text


@pytest.mark.parametrize("label", ["person", "chair"])
def test_persistent_center_obstruction(label):
    from floodlight.core.phrasing import Phraser
    from floodlight.messages import messages

    box = (0.31, 0.25, 0.7, 0.85)
    result = _run_scenario(label, [[box]] * 6)
    assert result and all(h.kind == HazardKind.OBSTACLE for h in result)
    assert all(h.ttc_s is None and h.severity == Severity.WARNING for h in result)
    assert result[0].t_ms >= 300
    assert label in Phraser(messages()).announcement(result[0]).text.lower()
    assert not _run_scenario(label, [[box]] * 3)
    assert not _run_scenario(label, [[(0.05, 0.25, 0.26, 0.85)]] * 6)
    assert not _run_scenario(label, [[box], [], [], [], [], [box], [box], [box]])


@pytest.mark.parametrize("rate_hz", [1, 2, 5])
def test_terrain_persists_at_configured_and_throttled_rates(rate_hz, monkeypatch):
    from floodlight import app
    from floodlight.config import Settings

    depth = np.tile(np.linspace(0.2, 0.8, 54, dtype=np.float32)[:, None], (1, 96))
    depth[40:] = 0
    monkeypatch.setattr(app, "DepthAnything", lambda _: lambda frame: depth)
    monkeypatch.setattr(app, "open_session", lambda *_: None)
    settings = Settings()
    settings.hazards.terrain.rate_hz = rate_hz
    monkeypatch.setattr(app, "verified", lambda *_: True)
    now = 0
    estimate = app.model_processors(settings, Path(), lambda: now).depth()
    interval = 2000 // rate_hz
    results = []
    for now in (0, interval, 3 * interval):  # One result is dropped.
        results.append(estimate(Frame(now, np.zeros((4, 4, 3), np.uint8), "test"), ()))
    assert not results[0] and not results[1] and results[2]
    now += 10 * interval
    assert not estimate(Frame(now, np.zeros((4, 4, 3), np.uint8), "test"), ())
