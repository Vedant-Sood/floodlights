# Floodlight

Floodlight is a desktop prototype for on-device video and audio hazard alerts.
It supplements a white cane or guide dog. Keep using your primary mobility aid.

Use it only in controlled, supervised tests. Silence does not establish
that a path is free of hazards. Never base a crossing decision on this app.

Start with the [keyboard guide](docs/USER_GUIDE.md) and
[installation instructions](docs/PACKAGING.md) for the source checkout,
isolated pipx wheel or unsigned Windows engineering build. Review
[verification limits](docs/CAPABILITIES.md) and the
[phone port assessment](docs/MOBILE_PORT.md). This is a desktop project.

## Run on Linux or Windows

Use Python 3.11 or 3.12 and uv. PortAudio handles default capture and earcons.
On Linux, PipeWire capture is available via `--mic pw-record`.
The default Linux speech backend also needs eSpeak NG. On Windows, the default
speech backend uses SAPI5.

```text
uv sync --locked
uv run --locked floodlight models pull
uv run --locked floodlight models verify
uv run --locked floodlight output-test
uv run --locked floodlight doctor --probe-camera
uv run --locked floodlight run --max-seconds 60
```

Model downloads run on request. The hazard pipeline uses cached models and works
offline. `floodlight models verify` checks the three core artifacts. Add
`--id voice` or `--id vlm` to verify the optional bundle you installed.

Replay local inputs together using a 16 kHz WAV file.

```text
uv run --locked floodlight run --video sample.mp4 --audio sample.wav --max-seconds 20
```

Use `--config config/default.yaml` with a copy of the configuration, or override
nested settings through environment variables such as `FLOODLIGHT_CAMERA__SOURCE`.
The camera pitch setting affects distance estimates and should match the mount.

## Verify the code

```text
uv run --locked nox -s check
```

Wave 1 covers hazard detection and fault reporting. See
[progress](docs/PROGRESS.md), [safety guidance](docs/SAFETY.md),
[privacy](docs/PRIVACY.md), and [the original build brief](work.md).

After installing the models, reproduce the generated end-to-end demonstration
with `uv run --locked floodlight demo`. It exercises the real ONNX models and
injects poor camera input during prerecorded replay. Live assistance is inactive
in this command. Use `floodlight output-test` to check the selected audio output
and `floodlight training --lesson degraded` to hear a practice earcon.

See [camera calibration](docs/CALIBRATION.md), [capability evidence](docs/CAPABILITIES.md),
and the [Wave 1 report](docs/WAVE_1_REPORT.md).

## Phase 2

See the [device test checklist](docs/DEVICE_TESTS.md) for setup, hardware checks and benchmarks.

See the [Phase 2 keyboard and voice guide](docs/WAVE_2.md) for offline speech,
saved routes and optional online providers, encrypted consented enrollment,
OCR and scene descriptions. Try a generated route without camera or models.

```text
uv run --locked floodlight nav --route examples/practice.json --gps examples/practice.gpx --max-seconds 12
```

Start the integrated application with `uv run --locked floodlight run --interactive`.
Type `help` for commands. People recognition and online maps default off.

## Perception review

See [the Phase 2.1 checks](docs/PERCEPTION.md) before hardware evaluation.

See [the detector comparison](docs/DETECTOR_EVALUATION.md) and
[the optional snapshot guide](docs/MULTIMODAL.md). The experimental
offline `look closer` command can suggest one object in a past image.
It can be wrong even when both models agree. Live alerts continue to
use the fast detectors. No snapshot weights download by default.

## Performance and evaluation

Review [what was measured](docs/PERFORMANCE.md) and the
[offline evaluation guide](docs/EVALUATION.md). After model installation
try `uv run --offline --locked floodlight eval --generated --report reports/local-eval.json`.
This command measures software dispatch without physical audio.
