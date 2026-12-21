# Evaluation

Tier A consists of independent deterministic geometry, state machine,
preprocessing, generated replay and fault-injection tests. Tier B exercises
the packaged model adapters using actual downloaded weights and ONNX Runtime
with separately generated inputs. Tier C requires consented, independently
labeled held-out clips, supervised trials and hardware verification. Tier C is
NOT EVALUATED.

Separate recording sessions and locations between development, calibration and
held-out validation. Freeze labels and matching rules before selecting
thresholds. Use one-to-one matching and mark alerts late after the useful
intervention window. Record warning lead time relative to closest approach and
missed critical events alongside per-category precision and recall, false alerts
per minute, duplicates, severity, directional and distance error, and acoustic
latency. Report uncertainty intervals with adequate samples. Keep each tier's
results independent.

Required field coverage includes lighting transitions, bad weather, reflections,
crowds, occlusion, curbs, steps, platform edges, poles, wires, glass, overhead
objects, quiet vehicles, parked and moving traffic, camera shake, changing
mounts, hardware faults, music and environmental noise. These real scenarios
have not been evaluated. See `reports/` for small generated-workload timings,
CPU provider and lockfile metadata.

## M12 offline event evaluation

Run with Python 3.11 or 3.12 from a checkout. Network access is only
needed to provision packages and the pinned core weights.

```sh
uv sync --locked
uv run --locked floodlight models pull
uv run --offline --locked floodlight models verify
uv run --offline --locked floodlight eval --generated --max-seconds 60 --report reports/local-generated.json
uv run --offline --locked floodlight bench --max-seconds 30 --report reports/local-bench.json
uv run --offline --locked floodlight soak --max-seconds 60 --report reports/local-soak.json
```

Bench and soak report every cycle, their counters and an aggregate vision rate
computed from summed accepted results and summed estimated replay milliseconds.
The replay-time estimate is capped by media duration and can include startup
and shutdown; it is not measured capture time. Inspect the `issues` list on
each cycle and the overall `status`. Missing fresh results, stale results,
unavailable output or stalled shutdown make diagnostics degraded or incomplete
and the command exits nonzero. A failed setup may leave an older report in
place; the command identifies it as prior output. These generated measurements
do not establish physical audio delivery or route safety.

The generated set contains two five-second, 640 × 360, 15 FPS clips.
One shows a large central chair with a warning-level obstacle label.
The other contains translated texture and a 330 Hz tone with no hazard
labels. This exercises real preprocessing, tracking, auditory inference,
freshness gates, hazard logic, cooldowns and arbitration. The tone is not
evidence of horn or siren recognition. There are no critical labels.
These drawings are development fixtures. Recording more timing samples
does not create independent events.

A separate real-model CLI smoke test runs with temporary media, the saved
practice route, GPX and null speech. It requires a camera-dark notice
and a matched generated obstacle. It has no physical audio requirement.

```sh
uv run --offline --locked python examples/check_replay.py
```

## Authorized local dataset

Keep recordings and location files outside the checkout. Give each clip its
own subdirectory containing constant-frame-rate `video.mp4`, optional
synchronized 16 kHz `audio.wav`, and UTF-8 `labels.json`. Omitted audio
disables capture. The hazard evaluator ignores GPX and does not start
navigation. Use the saved-route exercise separately. Label what is actually
present, include negative clips as an empty list and avoid duplicate video
files. Do not split one recording session across calibration and test sets.

```json
[
  {"t_start_ms": 750, "t_end_ms": 3150, "kind": "obstacle", "severity_min": "WARNING", "closest_ms": 3300, "bearing_deg": 12}
]
```

Time is relative to the first frame. The end marks the last useful warning
instant. Label kinds come from HazardKind in floodlight/core/types.py.
Signal state is never a hazard label. Use INFO, WARNING or CRITICAL.
Closest approach, camera-relative bearing in degrees (right positive) and
`distance_m` are optional. Omit uncertain ground truth. Error values
compare a matched dispatch with the fixed annotation. Interpret geometry
only where that annotation applies throughout the window.

```sh
uv run --offline --locked floodlight eval /private/dataset --max-seconds 180 --report reports/local-eval.json
```

Allow at least 1.5 extra seconds per clip for draining, plus load and
reporting overhead. Invalid or truncated input stops evaluation. A failed
run leaves any previous report in place. Reports exclude raw frames, audio,
names, directory paths and coordinates. Keep identifiers and hashes private.

## Reading the result

The evaluator observes software dispatch using a silent recorder with no
playback contention. It excludes health notices from hazard matches, counts
them separately, and marks scenarios with missing fresh model results as
degraded. A degraded negative clip cannot establish a false-alert rate for
usable negative footage. Missed labels still count. The overall observed
unmatched warning and critical rate uses all recorded time.

Within each scenario, match the same kind at or above the minimum severity.
The capture stamp cannot precede onset. First maximize one-to-one matches
through the deadline, considering critical labels and early deadlines first.
Reassign earlier matches only if they retain an eligible alert. Match
remaining labels within 500 ms after the deadline without displacing any
timely match. Include these in nominal recall and mark them late. Timely
recall excludes them. Unmatched alerts count against precision. Additional
eligible alerts for a matched event also count as duplicates. An unmatched
alert below all applicable minima counts as a severity shortfall.
A minimum is not an exact severity label.

Onset delay includes replay timing, inference, confirmation, fusion and
queueing through software selection. Lead time is closest approach minus
dispatch, so a negative value is already late for that reference point.
No report measures true acoustic onset. Empty denominators, unknown
geometry and unlabeled reference times are null. Only metric distances
contribute to distance error. Confidence intervals require independent
held-out observations. There are too few labelled events here.

## Dynamic quantization experiment

```sh
uv run --offline --locked python examples/quantize_models.py --repeat 5 --report reports/local-quantization.json
```

The developer tool verifies the two FP32 input files, converts signed and
unsigned 8-bit weights with ONNX Runtime, checks the graphs, and executes
the actual CPU adapters with one thread. It uses two generated chair
drawings, noise, silence and a tone. Each variant receives an untimed pass
before timed calls. Detector score comparisons use maximum retained scores
per class at the same 0.45 threshold. Audio uses mapped class scores.
The generated stimuli are for comparisons only. No static calibration occurs.
Outputs are temporary unless a new directory is supplied with `--output`.
They are never selected automatically, installed in the live registry
or approved for mobility use.
