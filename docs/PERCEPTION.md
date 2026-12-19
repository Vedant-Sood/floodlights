# Phase 2.1 review branch

Use a stationary setup under supervision. This is experimental and has no
mobility validation. Install the pinned detector before running the probes.

```sh
uv sync --locked
uv run --locked floodlight models pull --id detector
uv run --locked python examples/check_chair.py
uv run --locked floodlight inspect-view --camera 0 --max-seconds 15
uv run --locked floodlight run --interactive --no-mic --max-seconds 60
```

The inspection command samples detector labels and uncalibrated scores
alongside candidate rules twice a second. It opens no mic, writes no frames
and delivers no alerts. The normal pipeline also checks sensor health,
frozen frames, freshness, cooldown and speech priority. Type `describe` in
the interactive run. No detection cannot rule out a hazard.

## Findings

The [Nano export card](https://huggingface.co/inference4j/yolox-nano/blob/4c44ccc2c002e2b466fdccb67f3213ef4d6194e2/README.md)
specifies raw BGR, in conflict with the [tagged demo](https://github.com/Megvii-BaseDetection/YOLOX/blob/0.1.1rc0/demo/ONNXRuntime/onnx_inference.py).
With exactly the same pinned weights and generated pixels, changing
normalized RGB to raw BGR increased the two maximum chair scores from
0.00062 and 0.00044 to 0.869 and 0.838. Both pass the production decoder.
The old optimization test established equivalence to an incorrect input
contract. The replacement checks channel order, padding, float range and
tensor layout. Scores are neither probabilities nor accuracy measurements.

After normal collision and near-obstacle checks, a persistent central
person or chair covering the lower view can prompt a warning without a
collision claim, posture label or spoken distance. The provisional rule
requires stable camera evidence, four or more observations spanning at least
300 ms with no gap over 350 ms, and sustained central corridor coverage.
It can miss thin objects, small or occluded people and scenes with little
background texture. A large projection can trigger without a true obstruction.

Do not promote from generated examples alone. Measure false warnings and
misses on consented, held-out recordings including seated people, crowds,
chairs outside the path, head motion and overlapping objects.
