"""Compare dynamic INT8 candidates offline. This does not enable them for hazards."""

import argparse
import hashlib
import logging
import math
import platform
import tempfile
from pathlib import Path
from time import perf_counter_ns
from typing import Any

import numpy as np
import onnx
import onnxruntime as ort
import yaml
from onnxruntime.quantization import QuantType, quantize_dynamic

from floodlight.core.types import Frame
from floodlight.demo import chair
from floodlight.exercise import _git_state, _sha256, write_report
from floodlight.io.offline import protect_offline_process
from floodlight.models.adapters.audio_cls import YamNet
from floodlight.models.adapters.detector import YoloX
from floodlight.models.download import verified
from floodlight.models.registry import MODEL_DIR, model_cache, registry
from floodlight.models.runtime import open_session


def fixtures(name: str) -> list[np.ndarray]:
    """Use fixed development inputs solely to compare inference and output drift."""
    if name == "detector":
        noise = np.random.default_rng(17).integers(0, 256, (416, 416, 3), dtype=np.uint8)
        return [chair(0), chair(1), noise]
    t = np.arange(15360) / 16000
    return [
        np.zeros(15360, dtype=np.float32),
        np.asarray(0.04 * np.sin(2 * np.pi * 330 * t), dtype=np.float32),
        np.random.default_rng(17).normal(0, 0.03, 15360).astype(np.float32),
    ]


def probe(
    name: str, path: Path, inputs: list[np.ndarray], repeat: int
) -> tuple[dict[str, Any], np.ndarray]:
    """Time one verified baseline or locally derived ONNX graph through the actual adapter."""
    start = perf_counter_ns()
    session = open_session(path, [], 1)
    load_ms = (perf_counter_ns() - start) / 1e6
    labels_file = "coco.yaml" if name == "detector" else "audioset.yaml"
    labels = yaml.safe_load((MODEL_DIR / labels_file).read_text(encoding="utf-8"))
    if name == "detector":
        detector = YoloX(session, labels, dict.fromkeys(labels.values(), 0.45))

        def measure(data: np.ndarray) -> list[float]:
            objects = detector(Frame(0, data, "generated"))
            return [
                max((item.score for item in objects if item.label == label), default=0.0)
                for label in labels.values()
            ]
    else:
        audio = YamNet(session, labels)

        def measure(data: np.ndarray) -> list[float]:
            return [value for _, value in audio(data, 0)]

    baseline = np.asarray([measure(data) for data in inputs])
    values = []
    for _ in range(repeat):
        for data in inputs:
            start = perf_counter_ns()
            measure(data)
            values.append((perf_counter_ns() - start) / 1e6)
    values.sort()
    report = {
        "sha256": _sha256(path),
        "bytes": path.stat().st_size,
        "load_ms": round(load_ms, 2),
        "provider": session.get_providers()[0],
        "timed_calls": len(values),
        "adapter_ms": {
            key: round(values[math.ceil(q * len(values)) - 1], 2)
            for key, q in (("p50", 0.5), ("p95", 0.95), ("p99", 0.99), ("max", 1))
        },
    }
    if name == "detector":
        report["chair_hits_on_two_drawings"] = int(
            (baseline[:2, list(labels.values()).index("chair")] > 0).sum()
        )
    return report, baseline


def compare(name: str, directory: Path, repeat: int) -> dict[str, Any]:
    """Quantize a verified file to a new directory, never the model registry."""
    if name not in {"detector", "audio"}:
        raise ValueError("Select detector or audio.")
    spec = registry()[name]
    path = spec.path(model_cache())
    if not verified(path, spec):
        raise FileNotFoundError(f"Install and verify the {name} model first.")
    inputs = fixtures(name)
    fp32, reference = probe(name, path, inputs, repeat)
    results = {"FP32": fp32}
    for dtype in (QuantType.QInt8, QuantType.QUInt8):
        output = directory / f"{name}-{dtype}.onnx"
        if output.exists() or output.is_symlink():
            raise FileExistsError("Use an empty output directory.")
        quantize_dynamic(path, output, weight_type=dtype)
        graph = onnx.load(output, load_external_data=False)
        onnx.checker.check_model(graph)
        integer_ops = sum(
            node.op_type in {"ConvInteger", "MatMulInteger"} for node in graph.graph.node
        )
        if not integer_ops:
            raise ValueError("No integer kernels generated.")
        converted, scores = probe(name, output, inputs, repeat)
        converted["integer_ops"] = integer_ops
        converted["max_abs_score_delta"] = round(float(np.max(np.abs(reference - scores))), 6)
        results[str(dtype)] = converted
    return {
        "inputs_sha256": hashlib.sha256(b"".join(x.tobytes() for x in inputs)).hexdigest(),
        "variants": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--output", type=Path, help="Keep candidates in a new private directory.")
    parser.add_argument("--report", type=Path, default=Path("reports/local-quantization.json"))
    args = parser.parse_args()
    if not 1 <= args.repeat <= 100:
        parser.error("Choose 1 to 100 timing repetitions.")
    protect_offline_process()
    ort.disable_telemetry_events()
    logging.basicConfig(level=logging.WARNING)
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        if args.output:
            directory = args.output.resolve()
            if directory.is_relative_to(model_cache().resolve()):
                parser.error("Keep experiment files outside the model cache.")
            directory.mkdir(mode=0o700, parents=True)
        if args.report.resolve().is_relative_to(directory):
            parser.error("Keep the report outside the candidate directory.")
        result = {
            "tier": "B",
            "input": "generated development v1",
            "threads": 1,
            "method": "dynamic weight conversion, no calibration",
            "scope": "Adapter calls only. No live substitution or field evaluation.",
            "git": _git_state(),
            "platform": platform.platform(),
            "runtime": ort.__version__,
            "python": platform.python_version(),
            "onnx": onnx.__version__,
            "models": {
                name: compare(name, directory, args.repeat) for name in ("detector", "audio")
            },
        }
        write_report(args.report, result)
        print("Saved generated comparison. Live detector and audio models unchanged.")


if __name__ == "__main__":
    main()
