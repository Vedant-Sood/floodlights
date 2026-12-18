# Floodlight Wave 1 report

## Summary

Wave 1 is an experimental desktop hazard prototype. The actual CLI runs local
YOLOX Nano, Depth Anything V2 Small and YAMNet using ONNX Runtime. Generated
camera and audio inputs pass through capture, inference, freshness checks,
hazard rules, alert arbitration, and desktop dispatch. The demo reports when
live assistance is inactive and exercises degradation under poor camera input.

## Verification status

- **Implemented and verified with synthetic evidence.** Local file replay,
  priority and deduplication, geometric uncertainty rules, developer-only
  signal diagnostics, mono audio independence, pinned model download and
  inference, fault announcements and clean shutdown in the recorded reruns.
  Tier A covered scripted logic and explicit test adapters. Tier B used real
  weights and generated media.
- **Implemented, awaiting target verification.** Physical capture and
  output, eSpeak/SAPI and optional Piper, output retry after device removal,
  calibration accuracy, peak live workloads and measured acoustic preemption.
- **Partially implemented.** Timing and short soak reports are available.
  Extended reliability, measured audio drift, OS-level network verification,
  output buffering and device change handling need work. Offline training
  covers named earcons. Interactive keyboard repeat, cancel and status commands
  and screen-reader verification remain open.
- **Blocked for verification.** The runner lacks physical sensors, PortAudio
  output, the reference computer and labeled mobility recordings. Acoustic
  delivery, real hazard recall and warning lead time have no measured results.
- **Deferred.** Wave 2 voice, navigation, consented person enrollment, OCR
  and scene description, and Wave 3 optimization and packaging. Pedestrian
  signal interpretation requires separately validated crossing association.

## Reproduce

```text
uv sync --locked
uv run --locked floodlight models pull
uv run --locked floodlight demo
```

On a machine with audio, `uv run --locked floodlight output-test` plays a
tone, and `uv run --locked floodlight doctor --probe-camera --tone` checks
the hardware setup. Use `uv run --locked floodlight training --lesson degraded`
for a generated practice tone. Installation and OS dependencies are documented
in [README](../README.md).

## Test and benchmark observations

`uv run --locked nox -s check` passed on Linux with Python 3.11.18 and
Python 3.12.14. The final runs included Ruff, mypy and 39 passing tests. The
Linux/Windows GitHub Actions matrix passed on Python 3.11 and 3.12.
[Verified CI run](https://github.com/Vedant-Sood/floodlights/actions/runs/50270461084). Physical device tests remain open.

The generated replay measured the source tree in GitHub commit
`68bd5cc60c2d88717a7aaa5e475f55622291dc51a3e259d47bd2f130c41c004a` on
the managed Linux CPU environment with ONNX Runtime
1.32.0, the CPU provider, and speech disabled. The benchmark took 7.467 s.
Inference-only measurements in milliseconds were:

| Stage | Samples | p50 | p95 | p99 | Maximum |
|---|---:|---:|---:|---:|---:|
| Vision | 76 | 75 | 90 | 327 | 327 |
| Relative depth | 25 | 195 | 284 | 366 | 366 |
| Audio classification | 11 | 8 | 43 | 43 | 43 |

Vision capture-to-result age was 137 ms at p95. Depth capture-to-result
age was 360 ms at p95. Seven vision and three depth queue overflows were
recorded. Peak resident memory reported by Linux was 285,122,560 bytes. A
15.138-second soak started three replay cycles, with the third ending at the
budget. The process returned to one thread and eight open file descriptors
and recorded one stale or reordered depth result. The preceding benchmark
report was untracked when the soak recorded its Git status. The final alert
review then removed obsolete health notices and prevented false recovery or
readiness messages when replay ends or output is unavailable. See the raw
[benchmark](../reports/bench.json) and [soak](../reports/soak.json).

The benchmark used synthetic media and did not measure an audible alert,
event-onset latency, field accuracy, or end-to-end warning lead time. These
measurements do not satisfy a real-world or target-hardware gate.

## Model inventory and safety limits

The three pinned model files total 47,011,811 bytes. The
[registry](../floodlight/models/registry.yaml) records download sizes, source
revisions and SHA-256 hashes. The [model inventory](../MODELS.md) records
license sources. The Windows-only pypiwin32 shim publishes unknown license
metadata. See [dependency inventory](../THIRD_PARTY.md) and
[open blockers](BLOCKERS.md).

Floodlight supplements a white cane or guide dog. Silence provides no assurance
about the environment. Ground distance and motion estimates can fail on
unusual mounts and surfaces. The application omits unreliable details, keeps
traffic colors in diagnostics, and preserves independent mono audio warnings.
Any mobility testing requires supervision and established mobility aids.

## Review and remaining work

Check playback and preemption on real Linux and Windows audio paths. Collect
consented, independently labeled field recordings and verify warning lead time,
recall, false alerts and the calibration procedure. Reassess runtime and model
selection on the reference hardware before enabling further capabilities.
See [capability evidence](CAPABILITIES.md), [review](REVIEWS.md), and
[handoff](HANDOFF.md).
