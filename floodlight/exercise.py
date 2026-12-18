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
import tracemalloc
from collections.abc import Callable
from pathlib import Path

import onnxruntime

from floodlight.app import DesktopPipeline, Inputs, model_processors
from floodlight.config import Settings
from floodlight.demo import generate
from floodlight.io.audio_out import AudioOut, DesktopTTS, NullTTS
from floodlight.io.replay import monotonic_ms
from floodlight.models.registry import model_cache, registry


def _resources() -> dict[str, int]:
    result = {"threads": threading.active_count()}
    proc = Path("/proc/self")
    if proc.is_dir():
        try:
            result["open_file_descriptors"] = sum(1 for _ in (proc / "fd").iterdir())
            for line in (proc / "status").read_text(encoding="utf-8").splitlines():
                if line.startswith("VmRSS:"):
                    result["resident_bytes"] = int(line.split()[1]) * 1024
                elif line.startswith("VmHWM:"):
                    result["peak_resident_bytes"] = int(line.split()[1]) * 1024
        except OSError:
            logging.getLogger("floodlight.resources").debug("Process metrics unavailable.")
    return result


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _git_state() -> dict[str, str | bool | None]:
    try:
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL, timeout=2
        ).strip()
        changes = subprocess.check_output(
            ["git", "status", "--porcelain"], text=True, stderr=subprocess.DEVNULL, timeout=2
        )
        return {"revision": revision, "working_tree_dirty": bool(changes)}
    except (OSError, subprocess.SubprocessError):
        return {"revision": None, "working_tree_dirty": None}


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
    before = _resources()
    runs = []
    profiling = repeats and not tracemalloc.is_tracing()
    if profiling:
        tracemalloc.start()
    try:
        with tempfile.TemporaryDirectory(prefix="floodlight-demo-") as directory:
            video, audio = generate(Path(directory), min(6, seconds))
            dataset = {
                "version": "synthetic-offline-replay-v1",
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
                    model_processors(settings, cache),
                    output,
                    monotonic_ms,
                    demonstration=True,
                )
                asyncio.run(pipeline.run(remaining))
                runs.append(pipeline.timings.summary())
                if not repeats:
                    break
        outcome: dict[str, object] = {
            "tier": "B: real models, generated inputs",
            "duration_ms": monotonic_ms() - started,
            "os": platform.platform(),
            "python": platform.python_version(),
            "logical_cpus_reported": os.cpu_count(),
            "git": _git_state(),
            "config_sha256": hashlib.sha256(settings.model_dump_json().encode()).hexdigest(),
            "dataset": dataset,
            "available_providers": onnxruntime.get_available_providers(),
            "requested_providers": settings.runtime.providers,
            "onnxruntime": onnxruntime.__version__,
            "model_sha256": {name: spec.sha256 for name, spec in registry().items()},
            "resources_before": before,
            "resources_after": _resources(),
            "runs": runs,
            "acoustic_output_verified": False,
        }
        if profiling:
            current, peak = tracemalloc.get_traced_memory()
            outcome["python_heap_bytes"] = {"current": current, "peak": peak}
        if report is not None:
            report.parent.mkdir(parents=True, exist_ok=True)
            report.write_text(json.dumps(outcome, indent=2) + "\n", encoding="utf-8")
        return outcome
    finally:
        if profiling:
            tracemalloc.stop()
