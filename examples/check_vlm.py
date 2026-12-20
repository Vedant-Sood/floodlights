"""Generated development inputs only. The application never returns raw model text."""

import json
import platform
import sys
from time import perf_counter_ns

import numpy as np
import onnxruntime as ort
from check_chair import chair

from floodlight.io.offline import protect_offline_process
from floodlight.models.adapters.vlm import _generate, model_files, noun, prepare


def main():
    protect_offline_process()
    noise = np.random.default_rng(17).integers(0, 256, (416, 416, 3), dtype=np.uint8)
    cases = {
        "chair0": chair(0),
        "chair1": chair(1),
        "noise": noise,
        "flat": np.full_like(noise, 128),
    }
    print(platform.platform(), ort.__version__)
    for name, image in cases.items():
        start = perf_counter_ns()
        answer = _generate(prepare(image), model_files())
        elapsed = (perf_counter_ns() - start) / 1e6
        print(json.dumps([name, answer, noun(answer), round(elapsed, 2)]))
    if sys.platform == "linux":
        import resource

        print("Process peak RSS KiB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    main()
