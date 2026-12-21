"""Reproducible real-model synthetic replay and bounded soak diagnostics."""

import asyncio
import hashlib
import json
import logging
import os
import platform
import subprocess
import tempfile
import threading
import time
import tracemalloc
from collections.abc import Callable
from pathlib import Path
from typing import Any

import onnxruntime
import psutil

from floodlight.app import DesktopPipeline, Inputs, model_processors
from floodlight.config import Settings
from floodlight.exercise_setup import generate_bounded
from floodlight.io.audio_out import AudioOut, DesktopTTS, NullTTS
from floodlight.io.replay import monotonic_ms
from floodlight.models.registry import model_cache, registry


def _resources() -> dict[str, int]:
    """Current process resources. Excludes any separate speech processes."""
    proc = psutil.Process()
    result = {"python_threads": threading.active_count(), "threads": proc.num_threads()}
    try:
        memory = proc.memory_info()
        result["resident_bytes"] = memory.rss
        if hasattr(memory, "peak_wset"):
            result["peak_resident_bytes"] = memory.peak_wset
        if hasattr(proc, "num_handles"):
            result["open_handles"] = proc.num_handles()
        if hasattr(proc, "num_fds"):
            result["open_file_descriptors"] = proc.num_fds()
        status = Path("/proc/self/status")
        if status.is_file():
            for line in status.read_text(encoding="utf-8").splitlines():
                if line.startswith("VmHWM:"):
                    result["peak_resident_bytes"] = int(line.split()[1]) * 1024
    except (OSError, psutil.Error):
        logging.getLogger("floodlight.resources").debug("Process metrics unavailable.")
    return result


def write_report(path: Path, report: dict[str, Any]) -> None:
    """Atomically write a private JSON report after successful evaluation."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=path.parent, mode="w", encoding="utf-8", delete=False
    ) as stream:
        temp = Path(stream.name)
        try:
            json.dump(report, stream, indent=2, allow_nan=False)
            stream.write("\n")
            stream.close()
            temp.replace(path)
        finally:
            stream.close()
            temp.unlink(missing_ok=True)


class RunInfo:
    """Collect run identity and actual provider initialization for replay reports."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._sessions: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._started = monotonic_ms()
        self._cpu = time.process_time()
        self._before = _resources()
        self._git = _git_state()

    def loaded(self, name: str, provider: str, elapsed_ms: int) -> None:
        """Record a worker's active primary provider and session load time."""
        with self._lock:
            row = self._sessions.setdefault(name, {"providers": [], "load_ms": []})
            row["providers"].append(provider)
            row["load_ms"].append(elapsed_ms)

    def metadata(self) -> dict[str, Any]:
        elapsed = max(1, monotonic_ms() - self._started)
        cpu_ms = round((time.process_time() - self._cpu) * 1000)
        manifest = registry()
        precision = {"detector": "FP32", "audio": "FP32", "depth": "dynamic UINT8"}
        with self._lock:
            models = {
                name: {
                    "sha256": manifest[name].sha256,
                    "file_bytes": manifest[name].size_bytes,
                    "precision": precision[name],
                    **session,
                }
                for name, session in sorted(self._sessions.items())
            }
        return {
            "os": platform.platform(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "logical_cpus_reported": os.cpu_count(),
            "git": self._git,
            "config_sha256": hashlib.sha256(self.settings.model_dump_json().encode()).hexdigest(),
            "available_providers": onnxruntime.get_available_providers(),
            "requested_providers": self.settings.runtime.providers,
            "onnxruntime": onnxruntime.__version__,
            "models": models,
            "model_sha256": {name: details["sha256"] for name, details in models.items()},
            "resources_before": self._before,
            "resources_after": _resources(),
            "process_cpu_ms": cpu_ms,
            "process_cpu_percent": round(cpu_ms * 100 / elapsed, 2),
            "acoustic_output_verified": False,
        }


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _git_state() -> dict[str, str | bool | None]:
    project = Path(__file__).resolve().parent.parent
    if not (project / ".git").exists():
        return {"revision": None, "working_tree_dirty": None}
    try:
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=project,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=2,
        ).strip()
        changes = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=project,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=2,
        )
        return {"revision": revision, "working_tree_dirty": bool(changes)}
    except (OSError, subprocess.SubprocessError):
        return {"revision": None, "working_tree_dirty": None}


def _aggregate(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Sum cycle counts and replay estimates; never average cycle rates."""
    counts: dict[str, int] = {}
    for run in runs:
        for name, value in run["counts"].items():
            counts[name] = counts.get(name, 0) + value
    replay_ms = sum(run["estimated_replay_ms"] for run in runs)
    accepted = counts.get("vision_accepted", 0)
    unhealthy = [index for index, run in enumerate(runs, 1) if run["issues"]]
    return {
        "cycle_count": len(runs),
        "unhealthy_cycles": unhealthy,
        "counts": counts,
        "estimated_replay_ms": replay_ms,
        "accepted_vision_results": accepted,
        "accepted_vision_results_per_second": (
            round(accepted * 1000 / replay_ms, 2) if replay_ms else None
        ),
        "denominator_note": (
            "Sum of per-cycle estimates capped at media duration; includes startup and "
            "shutdown when shorter than the media, not measured capture time."
        ),
    }


def _cycle_issues(
    counts: dict[str, int], *, depth_enabled: bool, output_unavailable: bool
) -> list[str]:
    """Flag missing fresh results and known shutdown or output failures."""
    issues = [
        f"no_fresh_{name}_results"
        for name in ("vision", "audio", *(["depth"] if depth_enabled else []))
        if counts.get(f"{name}_accepted", 0) == 0
    ]
    for name in ("vision", "audio", *(["depth"] if depth_enabled else [])):
        if counts.get(f"{name}_stale_or_reordered", 0):
            issues.append(f"{name}_stale_or_reordered_results")
    if counts.get("shutdown_stalls", 0):
        issues.append("shutdown_stalls")
    if output_unavailable:
        issues.append("output_unavailable")
    return issues


def exercise(
    settings: Settings,
    seconds: float,
    *,
    emit: Callable[[str], None],
    repeats: bool = False,
    report: Path | None = None,
) -> dict[str, object]:
    """Replay generated inputs through the production pipeline and selected speech backend."""
    cache = model_cache()
    started = monotonic_ms()
    info = RunInfo(settings)
    runs: list[dict[str, Any]] = []
    profiling = repeats and not tracemalloc.is_tracing()
    if profiling:
        tracemalloc.start()
    try:
        with tempfile.TemporaryDirectory(prefix="floodlight-demo-") as directory:
            media_s = min(6, seconds) if repeats else seconds
            setup_budget = seconds - (monotonic_ms() - started) / 1000
            video, audio = generate_bounded(Path(directory), media_s, timeout_seconds=setup_budget)
            dataset = {
                "version": "synthetic-offline-replay-v2",
                "dimensions": [640, 360],
                "fps": 15,
                "media_seconds": media_s,
                "video_sha256": _sha256(video),
                "audio_sha256": _sha256(audio),
                "labelled_field_events": 0,
            }
            while True:
                remaining = seconds - (monotonic_ms() - started) / 1000
                if remaining < 0.1:
                    break
                tts = NullTTS() if settings.speech.engine == "null" else DesktopTTS(settings.speech)
                output = AudioOut(settings.audio, tts, emit)
                pipeline = DesktopPipeline(
                    settings,
                    Inputs(video, audio),
                    model_processors(settings, cache, on_session=info.loaded),
                    output,
                    monotonic_ms,
                    demonstration=True,
                )
                run_start = monotonic_ms()
                asyncio.run(pipeline.run(remaining))
                run_ms = monotonic_ms() - run_start
                summary = pipeline.timings.summary()
                counts = summary["counts"]
                assert isinstance(counts, dict)
                replay_ms = max(1, min(run_ms, round(media_s * 1000)))
                captured = counts.get("captured_frames", 0)
                accepted = counts.get("vision_accepted", 0)
                summary.update(
                    {
                        "run_ms": run_ms,
                        "estimated_replay_ms": replay_ms,
                        "estimated_accepted_vision_results_per_second": round(
                            accepted * 1000 / replay_ms, 2
                        ),
                        "frames_without_accepted_vision_result": max(0, captured - accepted),
                        "output_unavailable": output.unavailable,
                        "issues": _cycle_issues(
                            counts,
                            depth_enabled=settings.hazards.terrain.enabled,
                            output_unavailable=output.unavailable,
                        ),
                        "resources_after": _resources(),
                    }
                )
                runs.append(summary)
                if not repeats or counts.get("shutdown_stalls", 0):
                    break
        outcome: dict[str, object] = {
            "tier": "B: real models, generated inputs",
            "duration_ms": monotonic_ms() - started,
            **info.metadata(),
            "dataset": dataset,
            "scope": "Generated 640x360 replay. Parent process only, no interactive features.",
            "runs": runs,
            "aggregate": _aggregate(runs),
            "status": (
                "incomplete"
                if not runs or runs[-1]["counts"].get("shutdown_stalls", 0)
                else "degraded"
                if any(run["issues"] for run in runs)
                else "completed"
            ),
        }
        if profiling:
            current, peak = tracemalloc.get_traced_memory()
            outcome["python_heap_bytes"] = {"current": current, "peak": peak}
        if report is not None:
            write_report(report, outcome)
        return outcome
    finally:
        if profiling:
            tracemalloc.stop()
