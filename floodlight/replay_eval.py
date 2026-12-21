"""Offline labelled hazard evaluation through the desktop model and alert workers."""

import asyncio
import hashlib
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import soundfile as sf
from pydantic import TypeAdapter, ValidationError

from floodlight.app import DesktopPipeline, Inputs, model_processors
from floodlight.config import Settings
from floodlight.core.types import Announcement, Severity
from floodlight.event_eval import GRACE_MS, Dispatch, Label, Measurements
from floodlight.exercise import RunInfo, _sha256, write_report
from floodlight.io.replay import monotonic_ms
from floodlight.models.download import verified
from floodlight.models.registry import model_cache, registry


class EvaluationError(ValueError):
    """A safe diagnostic without label contents or user-supplied paths."""


@dataclass(frozen=True)
class Scenario:
    video: Path
    audio: Path | None
    labels: list[Label]
    digest: str
    duration_ms: int
    frame_count: int
    audio_windows: int

    @property
    def inputs(self) -> Inputs:
        """Never fall back to a live source if an audio file is omitted."""
        return Inputs(self.video, self.audio, no_mic=self.audio is None)


def read_scenarios(root: Path) -> list[Scenario]:
    """Validate local constant-rate clips and labels without using folder names in reports."""
    scenarios = []
    videos: set[str] = set()
    for directory in sorted(root.iterdir()):
        if not directory.is_dir() or directory.name.startswith("."):
            continue
        video, audio, label_file = (
            directory / file for file in ("video.mp4", "audio.wav", "labels.json")
        )
        if directory.is_symlink() or any(f.is_symlink() for f in (video, audio, label_file)):
            raise EvaluationError("Use ordinary local scenario files.")
        if not video.is_file() or not label_file.is_file():
            raise EvaluationError("Each scenario needs video.mp4 and labels.json.")
        if label_file.stat().st_size > 1_000_000:
            raise EvaluationError("Split the label file into smaller clips.")
        try:
            labels = TypeAdapter(list[Label]).validate_json(label_file.read_bytes())
        except ValidationError as error:
            raise EvaluationError(
                "Invalid labels. See docs/EVALUATION.md for fields and units."
            ) from error
        if len(labels) > 1000:
            raise EvaluationError("Split clips with more than 1000 events.")
        reader = cv2.VideoCapture(str(video))
        try:
            fps = reader.get(cv2.CAP_PROP_FPS)
            frames = reader.get(cv2.CAP_PROP_FRAME_COUNT)
            if not (0 < fps <= 240 and math.isfinite(frames) and frames >= 1 and reader.isOpened()):
                raise EvaluationError("Unreadable video or invalid duration.")
            duration = round(frames * 1000 / fps)
        finally:
            reader.release()
        if not 0 < duration <= 3600000 or any(
            max(label.t_end_ms, label.closest_ms or 0) > duration for label in labels
        ):
            raise EvaluationError("Label outside the clip or unsupported duration.")
        windows = 0
        if audio.exists():
            if not audio.is_file():
                raise EvaluationError("Invalid audio file.")
            info = sf.info(audio)
            if (
                info.samplerate != 16000
                or info.frames < 15360
                or abs(info.frames / 16 - duration) > 100
            ):
                raise EvaluationError("Use synchronized 16 kHz audio with a full model window.")
            windows = 1 + (info.frames - 15360) // 7680
        video_hash = _sha256(video)
        if video_hash in videos:
            raise EvaluationError("Duplicate video in this evaluation.")
        videos.add(video_hash)
        hashes = [video_hash, _sha256(label_file), _sha256(audio) if windows else "no-audio"]
        digest = hashlib.sha256("|".join(hashes).encode()).hexdigest()
        scenarios.append(
            Scenario(
                video, audio if windows else None, labels, digest, duration, round(frames), windows
            )
        )
    if not scenarios:
        raise EvaluationError("No evaluation scenarios.")
    return scenarios


class Recorder:
    """Observe dispatched alerts. There is no speech, earcon or simulated hearing."""

    severity: Severity | None = None

    def __init__(self) -> None:
        self.start_ms: int | None = None
        self.alerts: list[Dispatch] = []
        self.health: set[str] = set()

    def tick(self, t_ms: int) -> None:
        """No playback buffers are active."""

    def stop(self) -> None:
        """Nothing is kept playing after a dispatch."""

    def start(self, notice: Announcement, t_ms: int) -> None:
        if notice.dedupe_key == "first-run":
            self.start_ms = t_ms
        if notice.dedupe_key.startswith("health:") and notice.severity >= Severity.WARNING:
            self.health.add(notice.dedupe_key.removeprefix("health:"))
        if self.start_ms is None or notice.hazard_kind is None or notice.capture_ms is None:
            return
        self.alerts.append(
            Dispatch(
                notice.hazard_kind,
                notice.severity,
                t_ms - self.start_ms,
                notice.capture_ms - self.start_ms,
                notice.bearing_deg,
                notice.distance_m if notice.metric_distance else None,
            )
        )


def evaluate(
    settings: Settings, root: Path, report: Path, max_seconds: float, *, generated: bool
) -> dict[str, Any]:
    """Run all scenarios or fail without publishing a partial score."""
    if report.resolve().is_relative_to(root.resolve()):
        raise EvaluationError("Save reports outside the input directory.")
    started = monotonic_ms()
    scenarios = read_scenarios(root)
    needed = {"detector"}
    if settings.hazards.terrain.enabled:
        needed.add("depth")
    if any(s.audio for s in scenarios):
        needed.add("audio")
    for name in needed:
        spec = registry()[name]
        if not verified(spec.path(model_cache()), spec):
            raise FileNotFoundError("Missing or invalid model.")
    if sum(s.duration_ms + 1500 for s in scenarios) > max_seconds * 1000:
        raise EvaluationError("Increase the time budget or split the dataset.")
    info = RunInfo(settings)
    measurements = Measurements()
    runs = []
    for scenario in scenarios:
        recorder = Recorder()
        pipeline = DesktopPipeline(
            settings,
            scenario.inputs,
            model_processors(settings, model_cache(), on_session=info.loaded),
            recorder,
            monotonic_ms,
        )
        remaining = max_seconds - (monotonic_ms() - started) / 1000
        if remaining < (scenario.duration_ms + 1500) / 1000:
            raise EvaluationError("Insufficient time. Increase --max-seconds or split the dataset.")
        asyncio.run(pipeline.run(min(remaining, scenario.duration_ms / 1000 + 8)))
        summary = pipeline.timings.summary()
        counts = summary["counts"]
        assert isinstance(counts, dict)
        if counts.get("shutdown_stalls"):
            raise EvaluationError(
                "A worker missed its shutdown deadline. Close other workloads and retry."
            )
        if counts.get("captured_frames", 0) != scenario.frame_count:
            raise EvaluationError("Incomplete video replay. Check the codec and frame count.")
        if counts.get("captured_audio_windows", 0) != scenario.audio_windows:
            raise EvaluationError("Incomplete audio replay. Check the WAV length and load.")
        modalities = ["vision"]
        if settings.hazards.terrain.enabled:
            modalities.append("depth")
        if scenario.audio:
            modalities.append("audio")
        missing = [name for name in modalities if not counts.get(f"{name}_accepted")]
        degraded = bool(missing or recorder.health)
        measurements.add(scenario.labels, recorder.alerts, scenario.duration_ms, degraded=degraded)
        runs.append(
            {
                "scenario_sha256": scenario.digest,
                "media_ms": scenario.duration_ms,
                "labelled_events": len(scenario.labels),
                "hazard_dispatches": len(recorder.alerts),
                "audio": scenario.audio is not None,
                "degraded": degraded,
                "no_fresh_results": missing,
                "warnings": sorted(recorder.health),
                "timings": summary,
            }
        )
    dataset_hash = hashlib.sha256("".join(sorted(s.digest for s in scenarios)).encode()).hexdigest()
    result = {
        **info.metadata(),
        "tier": "B",
        "input": "generated development v1" if generated else "user-supplied local replay",
        "dataset_sha256": dataset_hash,
        "duration_ms": monotonic_ms() - started,
        "scenarios": len(runs),
        "degraded_scenarios": sum(bool(r["degraded"]) for r in runs),
        "measurement": "software dispatch, no playback or output contention",
        "matching": "one-to-one, timely first, same kind, minimum severity, no pre-onset capture",
        "grace_ms": GRACE_MS,
        "scores": measurements.report(),
        "runs": runs,
        "tier_c": "NOT EVALUATED",
    }
    write_report(report, result)
    return result
