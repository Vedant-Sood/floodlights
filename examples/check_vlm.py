"""Generated development inputs only. The application never returns raw model text."""

import hashlib
import json
import platform
import sys
from time import perf_counter_ns

import cv2
import numpy as np
import onnxruntime as ort

from floodlight.demo import chair
from floodlight.io.offline import protect_offline_process
from floodlight.models.adapters.vlm import _generate, model_files, noun, prepare


def cases():
    noise = np.random.default_rng(17).integers(0, 256, (416, 416, 3), dtype=np.uint8)
    partial = chair(0)
    cv2.rectangle(partial, (210, 250), (416, 416), (85, 85, 85), -1)
    wide = cv2.copyMakeBorder(chair(1), 0, 0, 180, 180, cv2.BORDER_REPLICATE)

    table = np.full_like(noise, 225)
    for x in (80, 330):
        cv2.line(table, (x, 170), (x, 345), (52, 72, 94), 18)
    cv2.rectangle(table, (50, 142), (360, 178), (52, 72, 94), -1)

    cup = np.full_like(noise, 225)
    blue = (180, 76, 35)
    cv2.ellipse(cup, (292, 212), (47, 60), 0, 0, 360, blue, 20)
    cv2.rectangle(cup, (95, 118), (282, 293), blue, -1)
    cv2.ellipse(cup, (188, 293), (94, 21), 0, 0, 360, blue, -1)
    cv2.ellipse(cup, (188, 118), (94, 21), 0, 0, 360, (75, 47, 22), -1)

    ball = np.full_like(noise, 225)
    cv2.circle(ball, (200, 210), 120, (24, 110, 230), -1)
    for angle in (0, 90):
        cv2.ellipse(ball, (200, 210), (120, 35), angle, 0, 360, (20, 20, 20), 5)
    grid = np.indices(noise.shape[:2]).sum(axis=0) // 16 % 2
    stripes = np.repeat((grid * 255).astype(np.uint8)[:, :, None], 3, axis=2)
    return {
        "chair0": chair(0),
        "chair1": chair(1),
        "noise": noise,
        "flat": np.full_like(noise, 128),
        "partial_chair": partial,
        "wide_chair": wide,
        "table": table,
        "cup": cup,
        "ball": ball,
        "stripes": stripes,
    }


def main():
    protect_offline_process()
    print(platform.platform(), platform.machine(), ort.__version__)
    for name, image in cases().items():
        start = perf_counter_ns()
        answer = _generate(prepare(image), model_files())
        elapsed = (perf_counter_ns() - start) / 1e6
        digest = hashlib.sha256(image.tobytes()).hexdigest()
        print(json.dumps([name, answer, noun(answer), round(elapsed, 2), digest]))
    if sys.platform == "linux":
        import resource

        print("Process peak RSS KiB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    main()
