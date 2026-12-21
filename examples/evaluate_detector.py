"""Compare two pinned detectors on identical local, labeled images. No live alerts."""

import argparse
import hashlib
import json
import os
import platform
import subprocess
from pathlib import Path
from time import perf_counter_ns

import cv2
import numpy as np
import onnxruntime as ort
import yaml

from floodlight.config import Scores
from floodlight.core.hazards.vision import VEHICLES
from floodlight.core.types import Frame
from floodlight.demo import chair
from floodlight.evaluation import score_frame
from floodlight.io.offline import protect_offline_process
from floodlight.models.adapters.detector import YoloX
from floodlight.models.download import verified
from floodlight.models.registry import MODEL_DIR, model_cache, registry
from floodlight.models.runtime import open_session


def generated():
    # Both colors share the same geometry and are development examples.
    for i in range(2):
        yield chair(i), [("chair", (115 / 416, 50 / 416, 319 / 416, 373 / 416))]
    yield np.random.default_rng(17).integers(0, 256, (416, 416, 3), dtype=np.uint8), []


def labeled(path, classes):
    root = path.resolve().parent
    cases = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cases, list) or not cases:
        raise ValueError("Expected a nonempty array of labeled examples.")
    for case in cases:
        file = (root / case["image"]).resolve()
        if not file.is_relative_to(root) or file.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            raise ValueError("Use PNG or JPEG files under the label directory.")
        image = cv2.imdecode(np.frombuffer(file.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError("Unreadable labeled image.")
        labels = []
        for obj in case["objects"]:
            if obj["label"] not in classes:
                raise ValueError("Unknown class in labels.")
            labels.append((obj["label"], tuple(obj["xyxy"])))
        yield image, labels


def benchmark(spec, labels, config, examples, repeat):
    path = spec.path(model_cache())
    if not verified(path, spec):
        raise SystemExit(f"Run floodlight models pull --id {spec.id}")
    start = perf_counter_ns()
    detector = YoloX(open_session(path, [], 1), labels, config["thresholds"])
    load_ms = (perf_counter_ns() - start) / 1e6
    times, seen, totals = [], set(), {}
    dataset = hashlib.sha256()
    for image, truth in examples:
        pixels = hashlib.sha256(image.tobytes()).digest()
        if pixels in seen:
            raise ValueError("Duplicate image in dataset.")
        seen.add(pixels)
        dataset.update(pixels)
        dataset.update(json.dumps([image.shape, truth]).encode())
        frame = Frame(0, image, "evaluation")
        predictions = detector(frame)
        score_frame(totals, truth, predictions)
        for _ in range(repeat):
            start = perf_counter_ns()
            detector(frame)
            times.append((perf_counter_ns() - start) / 1e6)
    return {
        "model": spec.id,
        "sha256": spec.sha256,
        "bytes": path.stat().st_size,
        "dataset_sha256": dataset.hexdigest(),
        "images": len(seen),
        "labeled_objects": sum(c.tp + c.fn for c in totals.values()),
        "per_class": {k: v.report() for k, v in sorted(totals.items())},
        "load_ms": round(load_ms, 2),
        "timed_calls": len(times),
        "detector_ms": {
            str(q): round(float(np.percentile(times, q)), 2) for q in (50, 95, 99, 100)
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--repeat", type=int, default=10)
    args = parser.parse_args()
    if not 1 <= args.repeat <= 100:
        parser.error("Use 1 to 100 repetitions.")
    protect_offline_process()
    labels = yaml.safe_load((MODEL_DIR / "coco.yaml").read_text(encoding="utf-8"))
    scores = Scores()
    thresholds = dict.fromkeys(labels.values(), scores.default)
    thresholds.update({name: scores.vehicle for name in VEHICLES if name in thresholds})
    thresholds["person"] = scores.person
    config = {"thresholds": thresholds, "iou": 0.5, "threads": 1, "repeat": args.repeat}
    models = registry(optional=True)
    results = []
    for name in ("detector", "tiny"):
        cases = labeled(args.labels, set(labels.values())) if args.labels else generated()
        results.append(benchmark(models[name], labels, config, cases, args.repeat))
    if results[0]["dataset_sha256"] != results[1]["dataset_sha256"]:
        raise SystemExit("Input changed between runs.")
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True)
    report = {
        "tier": "B",
        "dataset": "local labeled inputs" if args.labels else "generated development v1",
        "git": commit.stdout.strip() or "unknown",
        "config": config,
        "config_sha256": hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "runtime": f"ONNX Runtime {ort.__version__}, CPUExecutionProvider, FP32",
        "results": results,
    }
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
