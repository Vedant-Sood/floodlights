# M12 development measurements

The three checked-in reports come from a clean checkout of
[877630b](https://github.com/Vedant-Sood/floodlights/commit/877630b502d82d796a4e4d8c306f63d431b8a801ed95da7b491d8c1d5c1f04c6)
on Linux x86-64, Python 3.12.14, ONNX Runtime 1.32.0 CPU, a two-CPU quota
and three logical CPUs reported to Python. The host was shared. The runs
used generated inputs. No device or field performance is established.
See [instructions and scoring](EVALUATION.md) for the input and timing rules.

## Workload and limitations

- [Benchmark](../reports/bench.json). The 30-second budget included media
  preparation. Active replay lasted 13.868 seconds at 640 × 360. The app
  captured 200 frames and accepted 12 fresh vision results. Vision p95
  was 742 ms over 31 calls. Depth p95 was 3,336 ms over just four calls.
  Audio inference p95 was 244 ms over 21 calls. Alerts were unavailable
  through the physical output path. No dispatch latency can stand in for
  verified acoustic onset.
- [Labelled evaluation](../reports/eval.json). One generated warning-level
  obstacle produced a first dispatch at 922 ms and one duplicate. Both clips
  were degraded. There were no usable negative seconds and no critical
  labels. The nominal per-kind recall on a single drawing has no predictive
  value for mobility. A development run under heavier load missed the
  event. A separate CLI run matched it with two duplicates. These differences
  make throughput and false-alert measurements on representative devices
  important.
- [Branch run](https://github.com/Vedant-Sood/floodlights/actions/runs/50770727360).
  Ubuntu and Windows Python 3.12 each executed generated CLI replay with
  verified models, GPX and null speech. Both printed the camera limitation,
  matched the drawing with two duplicates and reported zero degraded
  evaluation clips. These runners, test durations and inputs cannot
  establish delivered output, accuracy or sustainable speed.
- [Conversion experiment](../reports/quantization.json). Fifteen timed calls
  per export on generated inputs, one CPU thread. Both QInt8 and QUInt8
  detector variants shrank to about 1.05 MB but missed both development
  drawings. The FP32 version detected both. Audio QInt8 and QUInt8 exports
  were about 4.98 MB each and slower than FP32. The quantizer emitted
  preprocessing guidance and a warning about an unsupported integer pad
  tensor. These are mixed graphs with integer kernels. The original weights
  remain selected. The pinned relative depth export already uses dynamic
  integer operators. No static calibration was attempted.

## Targets and next measurements

| Reference goal | Evidence or gap | Next step |
| --- | --- | --- |
| At least 10 fresh vision results/s | 0.87/s in the constrained run. Goal missed here. | Profile loading, scheduling, video decoding and inference separately. Compare one and two vision threads on the actual device. Preserve age limits. |
| Critical frame to audio p95 at most 300 ms | No labelled critical events or working physical output | Align independent visual onset and acoustic recording. Include buffering and interrupted speech. |
| Sound to audio p95 at most 1.2 s | No labelled sound events. A 960 ms window plus a 480 ms confirmation hop can already exceed the budget. | Measure class-specific onset and short transients under load before changing confirmation rules. |
| Peak RAM up to 1.5 GB with all ordinary features | Parent-only peak 305,598,464 bytes in bench. Interactive workers and speech children excluded. | Profile the whole process tree including speech, maps and vision on target devices. |
| At most 300 MB model files excluding stretch features | 127,525,620 bytes for core, voice, YuNet and SFace. Optional snapshot and Tiny comparison are separate. | See [inventory](../MODELS.md). Count native runtime and system voices separately before packaging. |
| Critical recall at least 0.95 | NOT EVALUATED | Freeze held-out labels and measure timely critical recall with confidence intervals. |
| At most two false warnings per minute walking | NOT EVALUATED | Record representative labelled negative clips with usable input. Investigate repeated alerts per hazard. |
| Parser accuracy at least 0.95 | Fixed command regression corpus passed. No representative held-out voice trial. | Score intent routing separately from transcription across speakers, noise and devices. |
| Ready within 10 s with cached models | Replay deliberately never announces live readiness. | Time device opening, first valid results and audible readiness on live hardware. |

An exploratory 18-second budget with one vision thread produced 5.10 fresh
results/s, and a separate two-thread run produced 2.12/s. Neither met the
goal. Both used null speech on the same shared host. These isolated runs do
not justify changing the default or reducing the freshness requirements.

## Reproduction

Run from a clean checkout after model installation. Use local report names
to preserve the historical measurements.

```sh
uv run --offline --locked floodlight eval --generated --max-seconds 60 --report reports/local-eval.json
uv run --offline --locked floodlight bench --max-seconds 30 --report reports/local-bench.json
uv run --offline --locked python examples/quantize_models.py --repeat 5 --report reports/local-quantization.json
```
