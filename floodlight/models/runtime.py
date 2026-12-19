"""Bound ONNX Runtime CPU parallelism and explicitly attempt EP fallback."""

import logging
from collections.abc import Sequence
from pathlib import Path

import onnxruntime as ort

CPU = "CPUExecutionProvider"


def open_session(model_path: Path, providers: Sequence[str], threads: int) -> ort.InferenceSession:
    """Create a session with the preferred available provider or CPU."""
    ort.disable_telemetry_events()
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    # Release idle CPU time to audio capture and other model workers.
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    # DirectML requires sequential execution and disabled memory pattern caching.
    options.enable_mem_pattern = False
    available = ort.get_available_providers()
    candidates = [provider for provider in providers if provider in available and provider != CPU]
    for provider in (*dict.fromkeys(candidates), CPU):
        selected = [provider, CPU] if provider != CPU else [CPU]
        try:
            session = ort.InferenceSession(
                str(model_path), sess_options=options, providers=selected
            )
        except Exception as error:
            if provider == CPU:
                raise
            logging.getLogger("floodlight.models").warning(
                "%s initialization failed (%s); trying the next provider.",
                provider,
                type(error).__name__,
            )
            continue
        if provider in session.get_providers():
            session.disable_fallback()
            return session
    raise RuntimeError("ONNX Runtime could not initialize the CPU provider.")
