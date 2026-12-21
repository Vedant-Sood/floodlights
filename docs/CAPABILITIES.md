# Capability verification

Status vocabulary is NOT_STARTED, IN_PROGRESS, BLOCKED, IMPLEMENTED_UNVERIFIED,
VERIFIED_SYNTHETIC, VERIFIED_REAL_INPUT, and VERIFIED_TARGET_HARDWARE.
The build environment is Linux x86-64 in Codex Cloud. Local checks use Python
3.11 and 3.12. No sensor, acoustic, screen-reader or labeled field validation
has taken place. Tier A tests use generated data and explicit test adapters.
Tier B exercises verified weights and actual ONNX Runtime on generated media.
Tier C is not evaluated.

| Capability | Status | Files and evidence | Limit and remaining check |
|---|---|---|---|
| Bootstrap, configuration and desktop CLI | VERIFIED_SYNTHETIC | `cli.py`, `config.py`, `noxfile.py`, `tests/test_bootstrap.py` | [GitHub Actions passed all four jobs](https://github.com/Vedant-Sood/floodlights/actions/runs/50270461084). Native device setup remains unverified. |
| Local file capture and replay | VERIFIED_SYNTHETIC | `io/frame_source.py`, `io/audio_source.py`, `tests/test_sources.py::test_deterministic_replay`, Tier B demo | Fixed-rate video replay and 16 kHz WAV. Test live devices, different clocks and unplug/reconnect. |
| Live webcam and microphone | IMPLEMENTED_UNVERIFIED | OpenCV and PortAudio source adapters | Test hardware and long-running timing on Linux and Windows. |
| Priority, phrasing and deduplication | VERIFIED_SYNTHETIC | `core/arbiter.py`, `core/phrasing.py`, `tests/test_alerts.py`, `tests/test_pipeline.py` | Simulated speech process preemption. Measure physical earcon preemption and warning lead time. |
| Earcons, speech and output recovery | IMPLEMENTED_UNVERIFIED | `io/audio_out.py`, `io/tts_child.py`, `io/earcons.py`, `output-test`, `training`, `tests/test_alerts.py` | Linux runner has no PortAudio runtime. Software playback cannot confirm acoustic delivery. Verify eSpeak/SAPI and optional Piper. |
| Model installation and runtime | VERIFIED_SYNTHETIC | `models/`, `tests/test_model_runtime.py`, `tests/test_model_adapters.py`, Tier B | All three pinned models verified on CPU. GPU and DirectML unverified. |
| Visual detection, tracking and collision cues | VERIFIED_SYNTHETIC | `workers/vision.py`, `core/tracker.py`, `core/hazards/vision.py`, `tests/test_hazard_scenarios.py` | Feature flow uses background motion and predicted corridor entry. No field accuracy evidence. See benchmark for stale results. Preprocessing corrected after a real-photo check; thresholds pending (B-004). |
| Calibration and distance | VERIFIED_SYNTHETIC | `core/calibration.py`, `calibration_profile.py`, `calibrate`, `tests/test_hazard_scenarios.py::test_ttc_and_distance_math` | Supports approximate and measured profiles, checks mount/source, and does not validate physical calibration automatically. |
| Experimental traffic signal colors | VERIFIED_SYNTHETIC | `workers/vision.py`, `tests/test_hazard_scenarios.py::test_signal_color_is_diagnostic_only` | Developer diagnostics default off, with no crossing instructions. Pedestrian signal classifier not started. |
| Relative terrain | VERIFIED_SYNTHETIC | `core/hazards/terrain.py`, Depth Anything V2 Small, `tests/test_hazard_scenarios.py::test_synthetic_terrain` | Relative estimates only. Curbs, poles, stairs and overhangs require real input validation. |
| Audio events and fusion | VERIFIED_SYNTHETIC | `core/hazards/audio.py`, `core/fusion.py`, YAMNet, `tests/test_hazard_scenarios.py` | Mono cue is independent of visual tracks. Directional fusion is exercised by unit tests; capture has no real direction estimator. Event-to-acoustic latency unmeasured. |
| Fault reporting and freshness | VERIFIED_SYNTHETIC | `core/freshness.py`, `workers/watchdog.py`, `tests/test_health.py`, `tests/test_temporal_integrity.py`, Tier B darkness/recovery | Native capture stalls, device changes, drift measurement and long-term recovery need target-hardware validation. |
| Offline runtime | VERIFIED_SYNTHETIC | `io/offline.py`, ONNX telemetry disabled, `tests/test_temporal_integrity.py::test_offline_mode_rejects_python_dns_and_connections` | Python socket and DNS hooks covered. OS-level native library egress unaudited. Loopback connect allowed only inside socketpair. Windows unverified. |
| CPU budgets and short soak | IN_PROGRESS | `exercise.py`, `reports/bench.json`, `reports/soak.json` | Generated workloads only. No independently labeled recall, acoustic latency or extended runtime validation. |
| Accessibility and training | IN_PROGRESS | Keyboard-accessible CLI, local output test, named offline earcon lessons | Repeat, cancel and status now have a keyboard path. Screen-reader testing remains open. |

### Independent review evidence

Tier A on Linux Python 3.11 and 3.12 adds `tests/test_pipeline.py` for stale
outputs, late history updates, empty input and replay status. The alert tests
inject device and TTS errors. The bootstrap tests exercise profile round trips
and output-test errors. Hazard scenarios cover configured horn thresholds,
current sound evidence, clipped boxes and enabled signal diagnostics.
These are VERIFIED_SYNTHETIC. See [review](REVIEWS.md) and the
[generated rerun](WAVE_1_REPORT.md). Live output, timing and accessibility
statuses remain unchanged. Earlier hosted CI evidence applies to the baseline.

## Phase 2 desktop build

Linux x86-64, Python 3.11 and 3.12. Tests below are in
`tests/test_commands.py` and `tests/test_navigation.py`. See
[setup and limitations](WAVE_2.md) and [model pins](../floodlight/models/optional.yaml).

| Feature | Status | Implementation and evidence | Still needed |
|---|---|---|---|
| M7 English commands | VERIFIED_SYNTHETIC | core/intents.py, workers/assistant.py, models/adapters/commands.py. test_command_corpus, test_voice_window_routing_and_confirmation_boundary and examples/check_voice.py with quantized Whisper tiny.en on ORT CPU | Live microphones, accents, noise, feedback and accessible controls |
| M8 saved routes | VERIFIED_SYNTHETIC | core/guidance.py, navigation.py, io/location.py. test_offline_cli_no_device_or_map_provider, test_location_dropout_and_recovery and generated GPX | Controlled field testing of drift, missed turns and incorrect routes |
| M8 online and serial | IMPLEMENTED_UNVERIFIED | providers/maps.py and io/location.py. test_map_requests uses mock HTTP and test_nmea_checksum_and_fix uses strings | Authorized services, routing terms and GPS hardware |
| M9 enrollment and deletion | VERIFIED_SYNTHETIC | storage/face_store.py, core/people.py. test_consent_and_encrypted_store with synthetic vectors | Desktop keyrings, recovery and secure storage review |
| M9 identification | IMPLEMENTED_UNVERIFIED | models/adapters/face.py. YuNet and SFace ORT CPU executed on generated arrays only | Consented inputs, match calibration, false matches and spoofing |
| M10 scene and reading | VERIFIED_SYNTHETIC | core/scene.py, workers/assistant.py and models/adapters/commands.py. test_generated_text, test_router_uncertainty_and_controls and generated replay with Tesseract 5.5.0 | Real signs, framing, lighting, spoken delivery and OCR errors |

Tier C NOT EVALUATED for all rows. No target hardware or real-input claim.

## Interactive input follow-up

VERIFIED_SYNTHETIC on Linux with Python 3.11 and 3.12. The microphone and
keyboard changes in io/audio_source.py, workers/assistant.py, app.py and
cli.py are covered by tests/test_interactive_input.py, tests/test_mic_rates.py
and tests/test_pipeline.py. Checks use simulated streams, controlled delays,
generated video and the saved GPX example. Live input, device recovery and
delivered alert timing on the reported laptop remain unverified.

Phase 2.1 VERIFIED_SYNTHETIC on Linux. models/adapters/detector.py and
core/hazards/vision.py have regression coverage in test_model_adapters.py
and test_persistent_center_obstruction. examples/check_chair.py executes
YOLOX Nano FP32 on ORT CPU. Human posture, field accuracy and acoustic
delivery are unverified. See PERCEPTION.md.

### PR 4 recovery checks

VERIFIED_SYNTHETIC on Linux Python 3.12 with simulated signals and test output.
See tests/test_pipeline.py for navigation dispatch and depth resumption
(app.py and workers/assistant.py), tests/test_mic_rates.py for overflow
isolation (io/audio_source.py and workers/audio.py), and
tests/test_interactive_input.py for repeat and interrupted voice input.
These deterministic tests use no neural models. See REVIEWS.md for the
separate generated CLI exercise. Live GPS, capture loss, recovery under
device load and acoustic delivery remain unverified.

### Linux capture follow-up

IMPLEMENTED_UNVERIFIED on target hardware. See io/linux_mic.py,
io/audio_source.py, cli.py, tests/test_linux_mic.py and tests/test_mic_rates.py.
The optional mic-test --voice path uses the verified local Whisper tiny.en
ONNX models. Simulated streams and recognition tests cannot verify a live
source, actual command recognition or physical alert timing.

### Phase 2.2 detector evaluation

VERIFIED_SYNTHETIC. examples/evaluate_detector.py and floodlight/evaluation.py.
tests/test_detector_evaluation.py covers deterministic matching and malformed
boxes. The real pinned Nano and Tiny ONNX exports ran on generated images
under Ubuntu CPU. See reports/detector-development.json. Held-out accuracy,
seated-person recall, phone resources and physical latency remain unmeasured.

### Phase 2.3 local snapshot

VERIFIED_SYNTHETIC. cli.py, workers/assistant.py, workers/snapshot.py,
models/adapters/vlm.py and app.py. Tier A uses tests/test_multimodal.py
for opt-in, model integrity, input layout, cancellation, expiry and
restricted output. Tier B uses the [pinned bundle](../MODELS.md) with
ONNX Runtime CPU on Ubuntu and generated examples/check_vlm.py and
examples/check_snapshot.py. Windows generated SAPI prompts went through
the real Whisper tiny.en export and command parser. See REVIEWS.md.
Tier C NOT EVALUATED. Physical performance and accessibility remain open.

The user reported working microphone capture after the Linux follow-up.
The selected source and recovery from device loss were not independently
verified. This report does not establish acoustic delivery or accuracy.

### M12 performance and evaluation

- VERIFIED_SYNTHETIC. Label validation and one-to-one software dispatch
  scoring in event_eval.py, replay_eval.py, app.py and core/phrasing.py.
  Tier A tests/test_event_eval.py covers overlap, severity, late delivery,
  unknown geometry, invalid data and degraded negatives. Tier B
  examples/check_replay.py exercises YOLOX Nano FP32, Depth Anything V2
  UINT8 and YAMNet FP32 on ORT CPU with generated inputs on Linux and Windows.
- VERIFIED_SYNTHETIC. exercise.py, demo.py and examples/quantize_models.py.
  Real CPU inference and provisional conversion measurements on generated
  images, noise, tone and silence. See [performance](PERFORMANCE.md).
  No candidate is deployed. Static calibration is BLOCKED by missing
  representative, authorized calibration data.
- IN_PROGRESS. Reference performance targets, all-feature peak memory and
  warning lead times. Tier C NOT EVALUATED. Physical alerts, labelled field
  accuracy and mobile performance remain unverified.

### M13 distribution and guides

- VERIFIED_SYNTHETIC on Linux x86-64 Python 3.12.14. floodlight/entry.py,
  scripts/build_desktop.py and scripts/check_install.py. Tier A uses
  tests/test_distribution.py for subprocess roles, package data and
  inventory checks. Tier B invoked examples/check_replay.py with the
  installed pipx command and the frozen program. Both used the three
  pinned ONNX Runtime CPU models and generated media. See REVIEWS.md.
- VERIFIED_SYNTHETIC on Windows hosted CI Python 3.12 at main 558cabc.
  The [Checks run](https://github.com/Vedant-Sood/floodlights/actions/runs/50774697819)
  built an unsigned console executable and passed installed-resource and
  generated replay checks with the pinned models. See
  [build instructions](PACKAGING.md). This is not release or device validation.
- IMPLEMENTED_UNVERIFIED. [Keyboard guide](USER_GUIDE.md) and installed
  desktop accessibility. Physical playback, device recovery and NVDA or
  Orca testing need supervised sessions. Tier C NOT EVALUATED.
- NOT_STARTED. Android and iOS clients. [Port mapping](MOBILE_PORT.md)
  documents proposed replacements, resource goals and test requirements.
  No phone deployment or performance claim.
