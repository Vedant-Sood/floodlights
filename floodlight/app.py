"""Desktop hazard pipeline with bounded, independent capture and inference."""

from __future__ import annotations

import asyncio
import logging
import math
import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Event, Lock, Thread
from typing import Generic, TypeVar

import cv2
import numpy as np
import onnxruntime as ort
import yaml
from numpy.typing import NDArray

from floodlight.calibration_profile import read_profile
from floodlight.config import Settings
from floodlight.core.arbiter import AlertArbiter
from floodlight.core.freshness import Freshness
from floodlight.core.fusion import fuse
from floodlight.core.hazards.audio import AudioHazards, loudness_db
from floodlight.core.hazards.terrain import TerrainHazards, TerrainRules
from floodlight.core.hazards.vision import VEHICLES, VisionHazards, VisionRules
from floodlight.core.health import Health, HealthEvent
from floodlight.core.phrasing import Phraser
from floodlight.core.types import Announcement, AudioWindow, Box, Clock, Frame, Hazard, Severity
from floodlight.io.audio_out import Playback
from floodlight.io.audio_source import microphone, wav
from floodlight.io.buffer import LatestBuffer
from floodlight.io.frame_source import frames
from floodlight.io.replay import ReplayClock, Timestamped, monotonic_ms
from floodlight.io.trace import Stages, Timings
from floodlight.messages import messages
from floodlight.models.adapters.audio_cls import YamNet
from floodlight.models.adapters.depth import DepthAnything
from floodlight.models.adapters.detector import YoloX
from floodlight.models.download import verified
from floodlight.models.registry import MODEL_DIR, registry
from floodlight.models.runtime import open_session
from floodlight.workers.assistant import Assistant
from floodlight.workers.audio import AudioWorker
from floodlight.workers.vision import Mount, VisionWorker
from floodlight.workers.watchdog import RestartBudget, Watchdog, worker_issue

T = TypeVar("T", bound=Timestamped)
VisionResult = tuple[list[Hazard], tuple[Box, ...]]

# A daemon thread cannot be forcibly stopped. Keep references to workers that
# missed shutdown so a later run does not overlap their device/model activity.
_stalled_workers: set[Thread] = set()
_stalled_workers_lock = Lock()
_SHUTDOWN_TIMEOUT_S = 3.0


def _check_stalled_workers() -> None:
    with _stalled_workers_lock:
        _stalled_workers.intersection_update(
            {worker for worker in _stalled_workers if worker.is_alive()}
        )
        if _stalled_workers:
            raise RuntimeError("A previous pipeline worker is still running after shutdown.")


def _remember_stalled_workers(workers: list[Thread]) -> None:
    with _stalled_workers_lock:
        _stalled_workers.update(worker for worker in workers if worker.is_alive())


@dataclass(frozen=True)
class Inputs:
    video: int | Path
    audio: int | str | Path | None
    no_mic: bool = False


@dataclass(frozen=True)
class WorkerStatus:
    due_since: int | None = None
    fault: bool = False
    ended: bool = False


class _Job(Generic[T]):
    """A restartable daemon thread with a latest-input mailbox."""

    def __init__(self, name: str, stop: Event, clock: Clock, restart_limit: int) -> None:
        self.name = name
        self.stop = stop
        self.clock = clock
        self.inbox: LatestBuffer[tuple[int, T]] = LatestBuffer()
        self._status = WorkerStatus()
        self._lock = Lock()
        self._restart = RestartBudget(restart_limit)
        self.thread: Thread | None = None

    @property
    def status(self) -> WorkerStatus:
        with self._lock:
            return self._status

    def mark(
        self, due_since: int | None = None, *, fault: bool = False, ended: bool = False
    ) -> None:
        with self._lock:
            self._status = WorkerStatus(due_since, fault, ended)

    def launch(self, work: Callable[[], None]) -> None:
        def run() -> None:
            while not self.stop.is_set():
                try:
                    work()
                    self.mark(ended=True)
                    return
                except Exception as error:
                    self.mark(fault=True)
                    reason = type(error).__name__
                    if self.name == "Microphone":
                        if len(error.args) > 1 and isinstance(error.args[1], int):
                            reason += f", code {error.args[1]}"
                        reason += ". Run floodlight mic-test with the same input"
                    logging.getLogger("floodlight.workers").warning(
                        "%s failed (%s).", self.name, reason
                    )
                    if not self._restart.allow(self.clock()) or self.stop.wait(0.25):
                        return

        self.thread = Thread(target=run, daemon=True, name=f"floodlight-{self.name}")
        self.thread.start()


@dataclass(frozen=True)
class Processors:
    vision: Callable[[], Callable[[Frame], VisionResult]]
    depth: Callable[[], Callable[[Frame, tuple[Box, ...]], list[Hazard]]] | None
    audio: Callable[[], Callable[[AudioWindow], list[Hazard]]]


def model_processors(
    settings: Settings,
    cache: Path,
    clock: Clock = monotonic_ms,
    *,
    assistant: Assistant | None = None,
    on_session: Callable[[str, str, int], None] | None = None,
) -> Processors:
    """Build lazy per-thread constructors for verified local ONNX artifacts."""
    manifest = registry()

    def session(model: str, threads: int) -> ort.InferenceSession:
        spec = manifest[model]
        model_path = spec.path(cache)
        if not verified(model_path, spec):
            raise FileNotFoundError(f"Run floodlight models pull --id {model}.")
        start = clock()
        loaded = open_session(model_path, settings.runtime.providers, threads)
        if on_session:
            on_session(model, loaded.get_providers()[0], clock() - start)
        return loaded

    def labels(name: str) -> dict[int, str]:
        return dict(yaml.safe_load((MODEL_DIR / name).read_text(encoding="utf-8")))

    def vision() -> Callable[[Frame], VisionResult]:
        camera, hazards = settings.camera, settings.hazards
        known = labels("coco.yaml")
        scores = hazards.min_score
        thresholds = {
            label: scores.vehicle
            if label in VEHICLES
            else scores.person
            if label == "person"
            else scores.default
            for label in known.values()
        }
        sizes_path = Path(__file__).parent / "core" / "data" / "object_sizes.yaml"
        heights = yaml.safe_load(sizes_path.read_text(encoding="utf-8"))
        rules = VisionRules(
            camera.hfov_deg,
            camera.height_m,
            camera.pitch_deg,
            hazards.corridor.width_frac_near,
            hazards.corridor.width_frac_far,
            hazards.ttc_critical_s,
            hazards.ttc_warning_s,
        )
        detector = YoloX(session("detector", settings.runtime.vision_threads), known, thresholds)
        profile = read_profile(camera.calibration_profile) if camera.calibration_profile else None
        mount = Mount(camera.hfov_deg, camera.height_m, camera.pitch_deg, camera.roll_deg, profile)
        return VisionWorker(
            detector,
            VisionHazards(rules, heights),
            mount,
            diagnostics=hazards.signal_diagnostics,
            observe=assistant.observe if assistant else None,
            fresh=lambda stamp: 0 <= clock() - stamp <= settings.runtime.vision_max_age_ms,
        ).process

    def depth() -> Callable[[Frame, tuple[Box, ...]], list[Hazard]]:
        terrain = settings.hazards.terrain
        corridor = settings.hazards.corridor
        model = DepthAnything(session("depth", settings.runtime.auxiliary_threads))
        rules = TerrainRules(
            terrain.edge,
            terrain.span,
            terrain.persist,
            terrain.near,
            corridor.width_frac_near,
            corridor.width_frac_far,
            # Tolerate one dropped result at the throttled depth rate.
            max(750, 2.5 * 2000 / terrain.rate_hz),
        )
        engine = TerrainHazards(rules)

        def estimate(frame: Frame, boxes: tuple[Box, ...]) -> list[Hazard]:
            depth = model(frame)
            if not 0 <= clock() - frame.t_ms <= settings.runtime.depth_max_age_ms:
                return []
            return engine.evaluate(depth, boxes, frame.t_ms)

        return estimate

    def audio() -> Callable[[AudioWindow], list[Hazard]]:
        classifier = YamNet(
            session("audio", settings.runtime.auxiliary_threads), labels("audioset.yaml")
        )
        engine = AudioHazards(settings.hazards.audio_threshold, settings.audio.indoors)
        return AudioWorker(
            classifier,
            engine,
            fresh=lambda stamp: 0 <= clock() - stamp <= settings.runtime.audio_max_age_ms,
        ).process

    return Processors(vision, depth if settings.hazards.terrain.enabled else None, audio)


def quality(image: NDArray[np.uint8]) -> str | None:
    """Identify sustained darkness or blur candidates without retaining pixels."""
    small = cv2.resize(image, (160, 90), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    if float(gray.mean()) < 25:
        return "camera_dark"
    if float(cv2.Laplacian(gray, cv2.CV_32F).var()) < 20:
        return "camera_blur"
    return None


class DesktopPipeline:
    def __init__(
        self,
        settings: Settings,
        inputs: Inputs,
        processors: Processors,
        playback: Playback,
        clock: Clock,
        capture_frames: Callable[[Event, ReplayClock], Iterable[Frame]] | None = None,
        capture_audio: Callable[[Event, ReplayClock], Iterable[AudioWindow]] | None = None,
        *,
        demonstration: bool = False,
        assistant: Assistant | None = None,
    ) -> None:
        self._settings = settings
        self._inputs = inputs
        self._processors = processors
        self._output = playback
        self._clock = clock
        self._assistant = assistant
        self._demonstration = demonstration
        self._replay = (
            demonstration or isinstance(inputs.video, Path) or isinstance(inputs.audio, Path)
        )
        self._capture_frames = capture_frames or self._frames
        self._capture_audio = capture_audio or self._audio_windows
        self._text = messages()
        self._phrasing = Phraser(
            self._text,
            settings.speech.units,
            settings.speech.step_length_m,
            settings.speech.directions,
        )
        cooldown = settings.hazards.cooldown_s
        self._arbiter = AlertArbiter((cooldown.info, cooldown.warning, cooldown.critical))
        self._health = Health()
        self._stop = Event()
        self._camera_health: LatestBuffer[tuple[int, str | None]] = LatestBuffer(50)
        self._last_read_ms: int | None = None
        self._mic_health: LatestBuffer[tuple[int, str | None]] = LatestBuffer(30)
        self._vision_boxes: LatestBuffer[tuple[int, tuple[Box, ...]]] = LatestBuffer()
        self._vision_results: LatestBuffer[tuple[Stages, list[Hazard]]] = LatestBuffer(12)
        self._audio_results: LatestBuffer[tuple[Stages, list[Hazard]]] = LatestBuffer(4)
        self._terrain_results: LatestBuffer[tuple[Stages, list[Hazard]]] = LatestBuffer(4)
        runtime = settings.runtime
        self._freshness = {
            "vision": Freshness(runtime.vision_max_age_ms),
            "audio": Freshness(runtime.audio_max_age_ms),
            "depth": Freshness(runtime.depth_max_age_ms),
        }
        self.timings = Timings()
        limit = settings.runtime.restart_limit
        self._camera = _Job[Frame]("Camera", self._stop, clock, limit)
        self._mic = _Job[AudioWindow]("Microphone", self._stop, clock, limit)
        self._vision = _Job[Frame]("Vision model", self._stop, clock, limit)
        self._depth = _Job[Frame]("Depth model", self._stop, clock, limit)
        self._sound = _Job[AudioWindow]("Audio model", self._stop, clock, limit)
        self._throttle = 0
        self._depth_resumed_ms = 0

    def _depth_interval_ms(self) -> float:
        return (2000 if self._throttle else 1000) / self._settings.hazards.terrain.rate_hz

    def _set_throttle(self, level: int, t_ms: int) -> None:
        """Apply a throttle level, restarting depth freshness when depth returns."""
        if self._throttle >= 3 > level:
            self._freshness["depth"] = Freshness(self._settings.runtime.depth_max_age_ms)
            self._depth_resumed_ms = t_ms
        self._throttle = level

    @property
    def unavailable(self) -> bool:
        """Report known loss of all sensing paths or alert output."""
        vision_lost = self._camera.status.fault or (
            self._vision.status.fault
            and (self._processors.depth is None or self._depth.status.fault or self._throttle >= 3)
        )
        sound_lost = self._inputs.no_mic or self._mic.status.fault or self._sound.status.fault
        return (vision_lost and sound_lost) or bool(getattr(self._output, "unavailable", False))

    def _frames(self, stop: Event, replay: ReplayClock) -> Iterator[Frame]:
        return frames(self._inputs.video, self._settings.camera, self._clock, stop, replay)

    def _read_block(self, stamp: int, rate: int, channels: int) -> None:
        self._last_read_ms = stamp

    def _audio_windows(self, stop: Event, replay: ReplayClock) -> Iterator[AudioWindow]:
        source = self._inputs.audio
        return (
            wav(source, stop, replay)
            if isinstance(source, Path)
            else microphone(
                source,
                self._clock,
                stop,
                on_read=self._read_block,
                on_overflow=lambda: self.timings.count("mic_input_overflow"),
            )
        )

    def _capture_camera(self, replay: ReplayClock) -> None:
        last_depth_ms = -1000
        last_vision_ms = -1000
        last_image = None
        last_changed_ms = replay.start_ms
        last_stamp = replay.start_ms - 1
        for frame in self._capture_frames(self._stop, replay):
            if self._stop.is_set():
                return
            if frame.t_ms <= last_stamp:
                self.timings.count("nonmonotonic_frames")
                continue
            last_stamp = frame.t_ms
            self.timings.count("captured_frames")
            thumbnail = cv2.resize(frame.image, (48, 27), interpolation=cv2.INTER_AREA)
            if last_image is None or not np.array_equal(thumbnail, last_image):
                last_changed_ms = frame.t_ms
            last_image = thumbnail
            frozen = frame.t_ms - last_changed_ms > 500
            self._camera_health.put(
                (frame.t_ms, "camera_frozen" if frozen else quality(frame.image))
            )
            self._camera.mark()
            if frozen:
                self.timings.count("frozen_frames")
                continue
            throttle = self._throttle
            if throttle < 2 or frame.t_ms - last_vision_ms >= 120:
                if self._vision.inbox.put((self._clock(), frame)):
                    self.timings.count("vision_queue_overflow")
                last_vision_ms = frame.t_ms
            else:
                self.timings.count("throttled_frames")
            if (
                self._processors.depth is not None
                and throttle < 3
                and frame.t_ms - last_depth_ms >= self._depth_interval_ms()
            ):
                if self._depth.inbox.put((self._clock(), frame)):
                    self.timings.count("depth_queue_overflow")
                last_depth_ms = frame.t_ms

    def _capture_microphone(self, replay: ReplayClock) -> None:
        for window in self._capture_audio(self._stop, replay):
            if self._stop.is_set():
                return
            self.timings.count("captured_audio_windows")
            if self._assistant and self._assistant.listening:
                self._assistant.audio.put(window)
            silent = loudness_db(window.pcm16k) < -85
            self._mic_health.put((window.t_ms, "mic_quiet" if silent else None))
            self._mic.mark()
            if self._sound.inbox.put((self._clock(), window)):
                self.timings.count("audio_queue_overflow")

    def _infer(
        self, modality: str, job: _Job[T], build: Callable[[], Callable[[int, T], None]]
    ) -> None:
        process = None
        gate = Freshness(self._freshness[modality].max_age_ms)
        while not self._stop.is_set():
            item = job.inbox.take_latest()
            if item is None:
                self._stop.wait(0.008)
                continue
            job.mark(self._clock())
            if process is None:
                process = build()
                if self._stop.is_set():
                    return
                # Model loading can outlast the sample that triggered it.
                item = job.inbox.take_latest() or item
            if gate.accept(item[1].t_ms, self._clock()):
                process(*item)
            else:
                self.timings.count(f"{modality}_expired_or_reordered_input")
            job.mark()

    def _build_vision(self) -> Callable[[int, Frame], None]:
        process = self._processors.vision()

        def consume(queued: int, frame: Frame) -> None:
            began = self._clock()
            hazards, boxes = process(frame)
            finished = self._clock()
            stage = Stages(frame.t_ms, queued, began, finished)
            self.timings.stages("vision", stage)
            if finished - frame.t_ms <= self._settings.runtime.vision_max_age_ms:
                self._vision_boxes.put((frame.t_ms, boxes))
            self._vision_results.put((stage, hazards))

        return consume

    def _build_depth(self) -> Callable[[int, Frame], None]:
        assert self._processors.depth is not None
        process = self._processors.depth()
        last: tuple[int, tuple[Box, ...]] | None = None

        def consume(queued: int, frame: Frame) -> None:
            nonlocal last
            last = self._vision_boxes.take_latest() or last
            began = self._clock()
            boxes = (
                last[1]
                if (
                    last
                    and abs(last[0] - frame.t_ms) <= 250
                    and 0 <= began - last[0] <= self._settings.runtime.vision_max_age_ms
                )
                else ()
            )
            hazards = process(frame, boxes)
            stage = Stages(frame.t_ms, queued, began, self._clock())
            self.timings.stages("depth", stage)
            self._terrain_results.put((stage, hazards))

        return consume

    def _build_sound(self) -> Callable[[int, AudioWindow], None]:
        process = self._processors.audio()

        def consume(queued: int, window: AudioWindow) -> None:
            began = self._clock()
            hazards = process(window)
            stage = Stages(window.t_ms, queued, began, self._clock())
            self.timings.stages("audio", stage)
            self._audio_results.put((stage, hazards))

        return consume

    def _notice(self, item: HealthEvent, t_ms: int) -> None:
        resumed = item.message_id == "resumed"
        severity = Severity.INFO if resumed else Severity.WARNING
        announcement = Announcement(
            self._text[item.message_id].format(**dict(item.args)),
            severity,
            None,
            "ack" if resumed else "degraded",
            f"health:{item.issue}",
            not resumed,
            t_ms + 9000,
        )
        self._arbiter.submit(announcement, t_ms)

    def _issues(self, watchdog: Watchdog, t_ms: int) -> dict[str, HealthEvent]:
        camera, microphone = self._camera.status, self._mic.status
        issues = {}
        if not camera.ended:
            issue = (
                "camera_lost"
                if camera.fault
                else watchdog.camera.issue(t_ms, "camera_lost", stall_ms=500, quality_ms=1000)
            )
            if watchdog.camera.bad_kind == "camera_frozen":
                issue = "camera_frozen"
            if issue:
                if issue == "camera_lost" and isinstance(self._inputs.video, Path):
                    issue = "video_replay_lost"
                issues["camera"] = HealthEvent("camera", issue)
        if not microphone.ended:
            issue = (
                "mic_lost"
                if microphone.fault
                else watchdog.microphone.issue(
                    t_ms,
                    "mic_lost",
                    stall_ms=500
                    if watchdog.microphone.last_ms is not None or self._last_read_ms is not None
                    else 1450,
                    read_ms=self._last_read_ms,
                    quality_ms=5000,
                )
            )
            if issue:
                if isinstance(self._inputs.audio, Path):
                    issue = "audio_replay_lost"
                issues["microphone"] = HealthEvent("microphone", issue)
        for modality, job, source, signal in (
            ("vision", self._vision, camera, watchdog.camera),
            ("depth", self._depth, camera, watchdog.camera),
            ("audio", self._sound, microphone, watchdog.microphone),
        ):
            if modality == "depth" and (self._processors.depth is None or self._throttle >= 3):
                continue
            status = job.status
            if status.fault:
                issues[job.name] = worker_issue(job.name, "model_lost")
            elif status.due_since is not None and t_ms - status.due_since > 500:
                issues[job.name] = worker_issue(job.name, "worker_stall")
            elif (
                not source.ended
                and signal.last_ms is not None
                and not source.fault
                and signal.bad_kind != "camera_frozen"
                and self._freshness[modality].stale(
                    t_ms,
                    max(signal.start_ms, self._depth_resumed_ms)
                    if modality == "depth"
                    else signal.start_ms + (960 if modality == "audio" else 0),
                    self._depth_interval_ms() if modality == "depth" else 0,
                )
            ):
                issues[job.name] = worker_issue(job.name, "stale")
        waiting_for_depth = (
            self._depth_resumed_ms > 0
            and self._freshness["depth"].last_capture_ms is None
            and self._depth.name not in issues
        )
        if self._processors.depth is not None and (self._throttle >= 3 or waiting_for_depth):
            issues["throttle"] = HealthEvent("throttle", "terrain_disabled")
        return issues

    def _submit_hazards(
        self,
        recent_audio: deque[Hazard],
        watchdog: Watchdog,
        t_ms: int,
    ) -> None:
        def submit(hazard: Hazard, max_age_ms: int) -> None:
            self.timings.record("capture_to_alert_decision_ms", t_ms - hazard.t_ms)
            notice = self._phrasing.announcement(hazard)
            self._arbiter.submit(
                replace(notice, expires_ms=min(notice.expires_ms, hazard.t_ms + max_age_ms)),
                hazard.t_ms,
            )

        while recent_audio and t_ms - recent_audio[0].t_ms > min(
            750, self._freshness["audio"].max_age_ms
        ):
            recent_audio.popleft()
        for modality, jobs in (
            ("audio", self._audio_results),
            ("vision", self._vision_results),
            ("depth", self._terrain_results),
        ):
            for stamps, hazards in jobs.drain():
                if modality == "depth" and (
                    self._throttle >= 3 or stamps.capture_ms < self._depth_resumed_ms
                ):
                    self.timings.count("depth_paused_or_before_resume")
                    continue
                if modality == "vision":
                    watchdog.report_latency(t_ms, stamps.completed_ms - stamps.started_ms)
                if any(h.t_ms != stamps.capture_ms for h in hazards):
                    self.timings.count(f"{modality}_timestamp_mismatch")
                    continue
                if not self._freshness[modality].accept(stamps.capture_ms, t_ms):
                    self.timings.count(f"{modality}_stale_or_reordered")
                    continue
                self.timings.count(f"{modality}_accepted")
                if modality == "audio":
                    recent_audio.extend(hazards)
                for hazard in hazards:
                    # Wave 1 audio is mono and cannot support directional association.
                    if modality == "vision":
                        fusion_started = self._clock()
                        hazard = fuse(hazard, recent_audio)
                        self.timings.record("fusion_ms", self._clock() - fusion_started)
                    submit(hazard, self._freshness[modality].max_age_ms)

    async def run(self, max_seconds: float) -> None:
        """Run until the replay ends or max_seconds elapses."""
        _check_stalled_workers()
        started = self._clock()
        replay = ReplayClock(started, self._clock)
        watchdog = Watchdog(started)
        assistant = self._assistant
        if assistant:
            assistant.mic_available = False
            assistant.keyboard_only = self._inputs.no_mic
        try:
            greeting = assistant.start() if assistant else ""
            if self._inputs.no_mic:
                greeting = self._text["mic_disabled"] + " " + greeting
            mode = (
                self._text["demo_inactive"]
                if self._demonstration
                else self._text["replay"]
                if self._replay
                else ""
            )
            start_notice = Announcement(
                " ".join(filter(None, (mode, self._text["safety"], greeting))),
                Severity.INFO,
                None,
                None,
                "first-run",
                False,
                started + 10000,
            )
            self._output.start(start_notice, started)
            self._camera.launch(lambda: self._capture_camera(replay))
            if self._inputs.no_mic:
                self._mic.mark(ended=True)
            else:
                self._mic.launch(lambda: self._capture_microphone(replay))
                self._sound.launch(lambda: self._infer("audio", self._sound, self._build_sound))
            self._vision.launch(lambda: self._infer("vision", self._vision, self._build_vision))
            if self._processors.depth is not None:
                self._depth.launch(lambda: self._infer("depth", self._depth, self._build_depth))
            recent_audio: deque[Hazard] = deque(maxlen=100)
            drained_at: int | None = None
            health_due = started
            previous_issues: set[str] = set()
            ready = False
            while (now := self._clock()) - started < math.ceil(1000 * max_seconds):
                self._output.tick(now)
                for stamp, state in self._camera_health.drain():
                    watchdog.camera.observe(stamp, state)
                for stamp, state in self._mic_health.drain():
                    watchdog.microphone.observe(stamp, state)
                self._submit_hazards(recent_audio, watchdog, self._clock())
                now = self._clock()
                if now >= health_due:
                    health_due = now + 100
                    issues = self._issues(watchdog, now)
                    live = (
                        not self._replay
                        and not self._camera.status.ended
                        and not self._mic.status.ended
                        and not getattr(self._output, "unavailable", False)
                        and watchdog.camera.bad_kind is None
                        and watchdog.microphone.bad_kind is None
                    )
                    was_ready = ready
                    if assistant:
                        assistant.mic_available = (
                            not self._mic.status.ended
                            and watchdog.microphone.last_ms is not None
                            and (
                                "microphone" not in issues
                                or issues["microphone"].message_id == "mic_quiet"
                            )
                        )
                        assistant.available = (
                            watchdog.camera.bad_kind is None
                            and "camera" not in issues
                            and self._vision.name not in issues
                            and not self._camera.status.ended
                        )
                        assistant.health = " ".join(
                            self._text[e.message_id].format(**dict(e.args)) for e in issues.values()
                        ) or (
                            "Input processing active."
                            if ready or self._replay
                            else "Sensors starting."
                        )
                        if self._inputs.no_mic:
                            assistant.health = (
                                assistant.health + " " if issues else ""
                            ) + self._text["mic_disabled"]
                        if getattr(self._output, "unavailable", False):
                            assistant.health += " " + self._text["assistance_unavailable"]
                    if not live or issues:
                        self._arbiter.cancel("ready")
                        self._arbiter.cancel("health:resumed")
                    if (
                        not ready
                        and live
                        and not issues
                        and all(
                            gate.last_capture_ms is not None
                            for name, gate in self._freshness.items()
                            if name != "depth" or self._processors.depth is not None
                        )
                        and watchdog.microphone.last_ms is not None
                    ):
                        ready = True
                        self._arbiter.submit(
                            Announcement(
                                self._text["ready"],
                                Severity.INFO,
                                None,
                                "ack",
                                "ready",
                                False,
                                now + 5000,
                            ),
                            now,
                        )
                    active = {event.issue for event in issues.values()}
                    for cleared in previous_issues - active:
                        self._arbiter.cancel(f"health:{cleared}")
                    previous_issues = active
                    for event in self._health.evaluate(issues, now):
                        if event.message_id == "resumed" and (not live or not was_ready):
                            continue
                        self._notice(event, now)
                    raised = watchdog.overload(now, 100)
                    if watchdog.throttle != self._throttle:
                        self._set_throttle(watchdog.throttle, now)
                    if raised and self._throttle == 1:
                        self._notice(HealthEvent("overload", "overload"), now)
                now = self._clock()
                if assistant:
                    if assistant.quit.is_set():
                        break
                    if assistant.cancel.is_set():
                        assistant.cancel.clear()
                        self._arbiter.cancel_prefix("command:")
                        self._arbiter.cancel_prefix("observation:")
                        if assistant.snapshot:
                            assistant.snapshot.cancel()
                            self._arbiter.cancel_prefix("snapshot:")
                        if self._output.severity == Severity.INFO:
                            self._output.stop()
                    if assistant.snapshot:
                        paused = self._throttle > 0 or assistant.fresh() is None
                        result = assistant.snapshot.update(paused, now)
                        if paused:
                            self._arbiter.cancel_prefix("snapshot:")
                        elif result:
                            self._arbiter.submit(result, now)
                    if not assistant.available:
                        self._arbiter.cancel_prefix("person:")
                    for reply in assistant.replies.drain():
                        if reply.earcon == "listening" and reply.dedupe_key != assistant.voice_key:
                            continue
                        if reply.dedupe_key.startswith("person:") and not assistant.available:
                            continue
                        self._arbiter.submit(reply, now)
                    # Include replies just drained from the worker, even when
                    # other speech will keep them queued for several ticks.
                    located = assistant.nav.current() is not None
                    if not assistant.nav.guide or not located:
                        self._arbiter.cancel_prefix("nav:")
                    if not assistant.nav.guide or located:
                        self._arbiter.cancel_prefix("navstate:")
                selected = self._arbiter.pop(now, self._output.severity)
                if selected is not None:
                    if assistant:
                        if (
                            selected.earcon == "listening"
                            and selected.dedupe_key != assistant.voice_key
                        ):
                            continue
                        if selected.dedupe_key.startswith("snapshot:") and (
                            not assistant.snapshot or not assistant.snapshot.current(selected)
                        ):
                            continue
                        if not assistant.navigation_reply_current(selected):
                            continue
                        assistant.last = selected
                    self._output.start(selected, now)
                    if assistant and selected.dedupe_key == assistant.voice_key:
                        assistant.cued.set()
                    if selected.capture_ms is not None and selected.dedupe_key.startswith(
                        "snapshot:"
                    ):
                        self.timings.record("snapshot_to_dispatch_ms", now - selected.capture_ms)
                    elif selected.capture_ms is not None:
                        self.timings.record(
                            "capture_to_desktop_dispatch_ms", now - selected.capture_ms
                        )
                        stream_start = getattr(self._output, "earcon_started_ms", None)
                        if stream_start is not None:
                            self.timings.record(
                                "capture_to_earcon_stream_start_ms",
                                stream_start - selected.capture_ms,
                            )
                if self._camera.status.ended and self._mic.status.ended:
                    drained_at = now if drained_at is None else drained_at
                    if now - drained_at >= 1300 and self._output.severity is None:
                        break
                await asyncio.sleep(0.008)
        finally:
            self._stop.set()
            try:
                try:
                    getattr(self._output, "close", self._output.stop)()
                finally:
                    if assistant:
                        assistant.close()
            finally:
                deadline = time.monotonic() + _SHUTDOWN_TIMEOUT_S
                stalled_workers = []
                for job in (self._vision, self._sound, self._depth, self._camera, self._mic):
                    if job.thread is not None:
                        job.thread.join(timeout=max(0, deadline - time.monotonic()))
                        if job.thread.is_alive():
                            stalled_workers.append(job.thread)
                            self.timings.count("shutdown_stalls")
                            logging.getLogger("floodlight.workers").warning(
                                "%s did not stop before the shutdown deadline.", job.name
                            )
                _remember_stalled_workers(stalled_workers)
